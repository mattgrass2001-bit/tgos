# Build, test, release and record results

How to set up the lab, run the tests and checks, build the image and its ISOs, make and publish a release, test on real
hardware, and record what was seen. Where everything stands now (the current version, the state of the lab on the
development PC, its VMs and snapshots, the latest results): [status.md](status.md). The verification levels (PHYSICAL,
VIRTUAL, UNIT, THEORETICAL, needs physical): [status.md](status.md#verification-levels).

The commands below were checked on 2026-12-14 against the scripts on `main` (5c9b454): each option is written as the script
parses it. Each procedure says when it last ran and links the evidence. A command with no recorded run in the form shown is
marked **[UNTESTED]**. Everything run in the lab is VIRTUAL.

## The lab

### Quick start
The lab is one container with Fedora 45 and every program that the scripts need. Nothing is installed on the PC, which may run TGOS
itself: it stays in Protected Gaming Mode. You need Linux with `/dev/kvm`, podman and root, 16 GB of memory (calculated, not tried: [what it needs](#what-it-needs)), and
20 GB of disk space for this example (200 GB to build images). What the container can reach on the PC, and what it cannot: [record](../evidence/fixes/real-pc/lab/README.md).
```
mkdir ~/tgos-lab                               # for all lab data, on ext4, xfs or btrfs
sudo lab/host-container.sh build
sudo LAB_MIN_FREE_GB=20 lab/host-container.sh start ~/tgos-lab
sudo lab/host-container.sh run bash            # a root shell in the lab, in this repository
```
These commands have no recorded run in this form, with `LAB_MIN_FREE_GB=20` **[UNTESTED]**; without it they ran on 2026-12-11
([record](../evidence/fixes/real-pc/lab/README.md)).

In that shell the lab's data is in `/srv/tgos-lab`. The next commands run the TGOS tools on a stock Fedora VM, not the TGOS image,
so the expected verdict is `NOT_MET`. They ran as written on 2026-12-11 in an empty lab, in under two minutes (VIRTUAL,
[log](../evidence/fixes/real-pc/lab/quick-start.txt)):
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
`vm-create.sh` refuses a name that exists. What `sudo lab/host-container.sh stop` removes: [below](#start-and-stop).

### What it is

The lab is one container with systemd, `tgos-lab`, on a Linux PC. `lab/host-container.sh` builds it from
[lab/host-container/Containerfile](../lab/host-container/Containerfile) (Fedora 45 and every program that `lab/*.sh` and the
tests need; image `localhost/tgos-lab:45`) and runs it. Nothing is installed on the PC. The PC may run TGOS itself and stays
in Protected Gaming Mode (E-066, [record](../evidence/fixes/real-pc/lab/README.md)). In the lab:

- the repository is `/work/tgos`, and all lab data lies under `/srv/tgos-lab`: images, VMs (`vms/NAME`), keys, the CA that
  signs the endorsement certificates of the virtual TPMs (`swtpm-ca`), and the lab registry's data (`registry`);
- VMs run in QEMU/KVM with OVMF and Secure Boot, a software TPM (swtpm) and an emulated Intel VT-d IOMMU. What they show is
  VIRTUAL; the best verdict there is `met_on_virtual_tpm` (header of `lab/release-test.sh`);
- containers inside the lab use the network 10.91.0.0/16. The lab container itself has podman's default, 10.88.0.0/16, and
  the same range inside broke its network (E-066).

The container may use KVM, tun, fuse and loop devices only, a private network behind podman's NAT, a read-only `/sys`, and
memory up to `LAB_MEMORY` without swap (default 7 GiB, or 70 % of the PC's when that is less). This guards against mistakes in test scripts, not against hostile
software: root in the container is root on the PC (header of [lab/host-container.sh](../lab/host-container.sh)).

Until 0.1.7 the lab ran in WSL on Windows, and every release up to 0.1.7 was made there (DEVELOPMENT.md section 2). Some
script headers and [tests/system/README.md](../tests/system/README.md) still show WSL commands. In the container the same
scripts run as written here.

### What it needs

- Linux with `/dev/kvm`, podman and root: `lab/host-container.sh` stops without root.
- A folder for all lab data, on ext4, xfs or btrfs. `start` refuses a folder with less than 100 GB free
  (`LAB_MIN_FREE_GB`, default 100); `LAB_MIN_FREE_GB=20` is enough for the [quick start](#quick-start). The
  script's header asks for 200 GB or more.
- Memory. The lab gets `LAB_MEMORY` MiB, 7,168 unless told otherwise ([D-281](decisions.md#d-281)), and its VMs together that much less
  `LAB_BUILD_MB` (default 1,024), which stay for the registry, the verifier and builds; `lab/host-container.sh memory` prints the numbers. That
  is enough for one VM of the default 6,144 MiB. A VM that does not fit starts with what is left if that is at least `LAB_VM_MIN_MB` (default
  2048), and `logs/boots.log` of the VM says how much it got; otherwise it waits up to `LAB_VM_WAIT` seconds (default 2400) for another VM to
  stop. A lab that exists keeps the limit it was started with.
- The person at the PC comes first (KI-326). `build`, `start`, `again` and `run` refuse while a game runs (`LAB_DURING_GAME=1` to do it all the
  same; `run bash`, `run lab/vm-stop.sh` and `run lab/vm-ssh.sh` always work). A VM waits until a quarter of the PC's memory stays free beside it
  (`LAB_KEEP_FREE_MB`); it does not shrink for that. When the PC has no memory left, the kernel ends the lab's programs before the person's.
- Internet for the downloads: Fedora's cloud images, the Bazzite base, bootc-image-builder and Fedora's repositories for the
  ISOs, and Fedora's build server and KDE for the image's compile step. The image build itself runs without network (`--network=none`).

### Commands on the PC itself

Every command that is run on the PC for the project and that could hold more than about 200 MB goes through `tools/capped.sh`, which has no exception for
"it only reads":

```
tools/capped.sh python3 -I my-analysis.py       # 1024 MiB, no swap; the kernel ends it at the limit, and nothing else
tools/capped.sh 4096 COMMAND...                 # the most it gives; refused while a game or the lab runs
sudo tools/capped.sh COMMAND...                 # for a command that needs root
```

All of the project's work on the development PC together stays within 8 GB: the limits of these commands and the lab's never add up to
more than 8,192 MiB, and those of the commands to 1,024 MiB while a game runs; one that does not fit any more is refused. A command that runs
already when a game starts keeps its limit, so stop it. `sudo`, `podman` and `flatpak` start their program outside of the limit: `capped.sh`
refuses them as its first word, but cannot see them inside a script. A command that crashes there leaves no crash record, because TGOS tells the person at the PC about each one, and some tests
crash a program on purpose. The journal is never read whole into a program: a week of it was over two million entries and took 27 GB as Python objects
(E-560). Give `journalctl` the filter (`-u`, `-t`, `--since`, `-n`) and read its output line by line.

### Start and stop

On the PC, from the repository's root:

```
sudo lab/host-container.sh build                          # once, and after a change under lab/host-container/
sudo lab/host-container.sh start DIR                      # DIR: the folder for all lab data
sudo lab/host-container.sh run bash                       # a root shell in the lab, in /work/tgos
sudo lab/host-container.sh run lab/vm-start.sh tgos-dev   # or one command
sudo lab/host-container.sh status                         # the container, its running VMs, its disk and memory
sudo lab/host-container.sh stop                           # stops the container AND REMOVES it
```

`build`, `start` and `run` ran on the development PC on 2026-12-11 ([record](../evidence/fixes/real-pc/lab/README.md),
[limits.txt](../evidence/fixes/real-pc/lab/limits.txt)). `status` and `stop` have no recorded run **[UNTESTED]**.

`stop` removes the container. What lies in the folders that `start` mounts stays: `DIR` itself (`/srv/tgos-lab`),
`DIR/containers` (the lab's own podman storage, with the images it built), `DIR/var-tmp`, and the repository. Everything
else that lies only inside the container is lost. `start` refuses while a container named `tgos-lab` exists, running or not.

### After a restart of the PC

The container survives a restart of the PC, stopped: it is not run with `--rm`. If the lab's data lies on the files of
`slow-disk.sh`, put them together again first (`up`, below). Then start the same container again:

```
sudo lab/host-container.sh again
```

**[UNVERIFIED]**: this repository has no record of it. `stop` and then `start` would make a new container instead and lose
what lay only in the old one. The lab registry and the verifier that a release run started are gone after a restart; a
continued release run starts both again ([below](#continue-after-a-failed-step)). The lab on the development PC:
[status.md](status.md#the-lab).

### Clean up after a run

A lab on a PC keeps every VM, ISO and image until somebody deletes it. On the development PC that grew to 416 GB in eleven days. When a run is over and
its records are in the repository, delete the VMs that no open task names (`lab/vm-stop.sh NAME`, then the folder `/srv/tgos-lab/vms/NAME`), the ISOs and disk
images of versions that are released or given up (`/srv/tgos-lab/images`, `/srv/tgos-lab/release`), and the images that no tag needs (`podman image prune` in the lab's
shell). On btrfs a VM's disk takes more room than `du` shows, because rewritten parts keep the old ones: `tgos-dev` showed 42 GB and took 65 GB. `sudo compsize -x FOLDER` shows the real size.

### The lab's shell

Scripts source `lab/lib.sh`, which turns on `set -euo pipefail`. Sourcing it in an interactive shell does that to the shell.

### The lab's data on a slow disk

For a PC whose SSD is too small, `lab/host-container/slow-disk.sh` keeps the lab's data in one file on a hard disk, with a
file on the SSD in front of it that takes the writes (dm-writecache):

```
sudo lab/host-container/slow-disk.sh create IMAGE CACHE [GB] [CACHE-GB]   # once; defaults 600 and 32
sudo lab/host-container/slow-disk.sh up IMAGE CACHE DIR                   # after every restart of the PC
sudo lab/host-container/slow-disk.sh down DIR                             # write everything back, then take them apart
```

The two files belong together: until `down`, IMAGE lacks what is in CACHE, so never mount IMAGE alone. Programs that ask for
a flush do not wait for it, so a power failure can cost the last writes and, in the worst case, the lab's file system: keep
nothing there that cannot be made again. On an NTFS disk the script unmounts the disk and works on the file's places on the
partition; while the lab is up, nothing can mount that disk. The settings and the speeds measured on 2026-12-11 are in the
script's header, the faults on the way in the [record](../evidence/fixes/real-pc/lab/README.md).

### Checks of the lab itself

```
sudo lab/host-container.sh run lab/host-container/limits.sh
```

What the container can reach on the PC. Run it after every change of `lab/host-container.sh` and on a new PC. It must say
`no` for everything that belongs to the PC (its TPM, disks, Windows' partition, memory, NVRAM, writing to `/sys`, and the
NVMe disk from a privileged container inside the lab) and `YES` for the rest (KVM, loop devices, containers inside, their own
address range, the network). The device numbers in the script are those of most PCs: compare them with
`/sys/class/block/*/dev` first. Last run: 2026-12-11 ([limits.txt](../evidence/fixes/real-pc/lab/limits.txt)).

```
sudo lab/host-container.sh run lab/host-container/test-files.sh
```

Fetches `grub2-efi-x64` 2.12-81 and 2.12-83 and `grub2-efi-x64-cc` 2.12-83 from Fedora and `shim-x64` 16.1-7 from
AlmaLinux. Each is accepted only with the SHA-256 on record and a valid signature of its distribution, and it is unpacked
under `/srv/tgos-lab`, never installed. Without these files three unit tests are skipped ([below](#unit-tests)). They were in
place for the unit tests of E-066 (2026-12-11).

## The lab's scripts

What each script does and the arguments it takes, read from its code. Run them in the lab shell, from `/work/tgos`. The
sections below say which ones a release runs, and when each procedure last ran.

**The container** (on the PC, with `sudo`; see [above](#the-lab))

| Script | Arguments | What it does |
|---|---|---|
| `lab/host-container.sh` | `build`, `start DIR`, `run CMD...`, `status`, `stop` | the lab container |
| `lab/host-container/slow-disk.sh` | `create IMAGE CACHE [GB] [CACHE-GB]`, `up IMAGE CACHE DIR`, `down DIR` | the lab's data on a hard disk, with a write cache on the SSD |
| `lab/host-container/limits.sh` | none; run through `host-container.sh run` | what the container can reach on the PC |
| `lab/host-container/test-files.sh` | none; `TGOS_LAB` (default `/srv/tgos-lab`) | packages for three unit tests |
| `lab/host-container/loop-nodes.sh` | none | run by the container's service `lab-loop-nodes`: device nodes for new loop devices and their partitions, nothing else |

**VMs, verifier and helpers**

| Script | Arguments | What it does |
|---|---|---|
| `lab/fetch-images.sh` | none | downloads the Fedora 45 Cloud images (Generic and UEFI-UKI), checks the OpenPGP signature of their CHECKSUM file with Fedora's key, then each SHA-256 |
| `lab/vm-create.sh` | `NAME [--base IMAGE] [--size 40G] [--mem 6144] [--cpus 4] [--ssh-port PORT] [--user tgos] [--cloud-init] [--vars FILE] [--pcr-banks sha1,sha256]` | a VM in `/srv/tgos-lab/vms/NAME`: a disk over IMAGE (without `--base` an empty one, for installer VMs), a variable store with Microsoft's keys and a blank one, a vTPM whose EK certificate the lab CA signs. SSH port: the first free from 2222. Refuses a name that exists |
| `lab/vm-start.sh` | `NAME [--sb on\|off] [--tpm on\|off] [--iommu on\|off] [--gui] [--cdrom ISO] [--boot cdrom\|disk] [--wait-ssh SECS] [--extra "ARGS"]` | starts the VM without a display (defaults: everything on). Console log: `vms/NAME/logs/serial.log`. `--gui` was written for WSL's windows |
| `lab/vm-stop.sh` | `NAME [--force] [--timeout SECS]` (120) | ACPI power-off through QMP, forced after the timeout; stops the VM's swtpm too |
| `lab/vm-ssh.sh` | `NAME [command...]` | a command, or a shell, in the VM over SSH |
| `lab/vm-snapshot.sh` | `NAME create\|revert\|delete TAG`, `NAME list` | whole-machine snapshot of a stopped VM: disk, both variable stores and the vTPM state together |
| `lab/verifier-start.sh` | `[PORT]` (8080) | the development verifier as the transient unit `tgos-verifier`, trusting only the lab CA. Guests reach it at `http://10.0.2.2:PORT` |
| `lab/deploy-tgos.sh` | `VM` | copies `src/tgos` and the well-known key data into a guest, such as the quick start's Fedora VM, and installs its runtime packages |
| `lab/windows-disk.sh` | `OUT.raw [MIB]` (32768) | a disk with the partitions that Windows 11's setup makes, and no Microsoft software, for tests of the installer |
| `lab/vm-console.py` | `VM [--user tgos] [--password-file FILE] [--timeout SECS] -- COMMAND...` | logs in on the serial console with the lab console password and runs commands |
| `lab/vm-display.py` | `VM COMMAND...`: `shot`, `click`, `type`, `typefile`, `key`, `wait`, `until`, `color` | the screen of a VM: pictures, mouse and keys through QMP |
| `lab/mokmanager-enroll.py` | `VM [--password universalblue] [--timeout SECS] [--transcript FILE]` | confirms a queued key in MokManager over the serial console, with the keys a person would press |
| `lab/pty-drive.py`, `lab/pty-screen.py` | `SECONDS 'REGEX=>ANSWER'... -- COMMAND`, `SECONDS COMMAND` | answer a program's questions, or print the screen it left, for tests on TGOS, which has no `expect` or `script` |
| `lab/xcheck-credential.sh` | `[VM]` (`fc45-generic`) | the verifier's `TPM2_MakeCredential` checked against a (virtual) TPM |

The Python helpers run as `python3 lab/NAME.py ...`. `lab/guest/` and `lab/suite/guest/` hold what other scripts run inside
guests.

**The image and its media** ([below](#the-image-and-the-isos))

| Script | Arguments | What it does, and where it writes |
|---|---|---|
| `lab/image-build.sh` | `[--tag TAG] [--build-id ID] [--no-cache] [--evidence DIR] [--evidence-only] [--repro-check] [--base REF@sha256:DIGEST --variant desktop\|nvidia-open]` | builds `localhost/tgos:dev` (or TAG); evidence to `evidence/M4` unless `--evidence DIR` |
| `lab/image-iso.sh` | `[--qcow2] [--iso] [--iso-unattended] [--all] [--image REF] [--out DIR] [--replace]`, or `--iso-unattended --stock --image REF`; `EVID=DIR`, `BIB_CPUS` (default `0-9`) | the LAB disk image, the installer ISO and the LAB-unattended ISO, into `/srv/tgos-lab/images/tgos/` (or `--out DIR`); evidence to `evidence/M4` unless `EVID`. For a released version (its installer ISO's checksum is in `release/`) it stops before building if it would write over that version's files in the output folder or into its release-run evidence folder `evidence/M4/<x.y.z>/iso`, unless `--replace`; a developer build that still carries a released version's number goes into its own folder with `--out` (E-206 wrote over 0.1.8's LAB ISO manifest; `tests/test_image_iso_guard.py`). With `--stock`, a LAB-unattended ISO of a stock Bazzite with only the lab's login and the MOK step, into `/srv/tgos-lab/images/stock-bazzite/` **[UNTESTED]** |
| `lab/iso-interactive-finish.sh` | `IN.iso OUT.iso` | makes bootc-image-builder's installer ISO really interactive (`image-iso.sh` calls it) |
| `lab/image-inspect.sh` | `iso FILE [NAME] [IMAGE]`, `qcow2 FILE [NAME]` | checks of an ISO or disk image without booting it; `evidence/M4/inspect-NAME.txt` |
| `lab/image-offline-tests.sh` | `ks\|grubenv\|mokcheck [IMAGE]`, `bootentries BOOTCOPY [IMAGE] [NAME]` | tests inside the built image that boot nothing; `evidence/M4/` |
| `lab/image-anaconda-probe.sh` | `ISO_MANIFEST_JSON` | how the installer's Anaconda deploys the image and whether it reads the image's kernel arguments, read from its package; `evidence/M4/anaconda-ostreecontainer-kargs.txt` |
| `lab/image-bib-probe.sh` | `[IMAGE]` | why `image-iso.sh` passes `--force-repo`: how bootc-image-builder finds the repositories for an image that calls itself `tgos`; `evidence/M4/bib-repository-lookup.txt` |
| `lab/image-hardening-experiment.sh` | none; output to stdout | whether taking `CAP_SYS_RAWIO` away closes the IOMMU downgrade gap (suite test N-11), on a throw-away Fedora VM; its record is `evidence/M4/iommu-lock-experiment-fc45.txt` |

**Tests of the image in VMs**

| Script | Arguments | What it does, and where it writes |
|---|---|---|
| `lab/image-validate.sh` | `create\|protected\|general\|all` | `create`: the VM `tgos-dev` from the newest LAB disk image (64 GB, 6 GB, 4 CPUs; the kernel key enrolled with `virt-fw-vars` instead of MokManager; sshd switched on over the serial console). `protected`: what is enforced and measured in the default boot. `general`: the same in General mode, then back. Always `evidence/M5/tgos-dev-*.txt` |
| `lab/image-install-test.sh` | `[--firstboot-only] [ISO]` (newest `*-LAB-unattended.iso`); `EV=DIR` (default `evidence/M5`) | deletes the VM `tgos-iso`, installs it from the unattended ISO, confirms the kernel key in the real MokManager, then status and attestation |
| `lab/image-update-test.sh` | `registry`, `publish SRC`, `guest-trust`, `negative`, `update VER`, `rollback`, `fallback VER` | the lab registry `registry.tgos.lab:5000` and signed updates on `tgos-dev` |
| `lab/image-runtime-checks.sh` | `VM VERIFIER_URL VERIFIER_PUBKEY`; `OUT=DIR` | runtime enforcement: a masked hardening unit, `systemd-sysctl` run again, `systemd.mask=` on the measured command line |
| `lab/image-leave-test.sh` | `publish-base`, `leave [VM]` | `bootc switch` to the unchanged Bazzite base and what TGOS leaves behind; then `bootc rollback`, and TGOS must be back, protected |
| `lab/image-nvidia-test.sh` | `VERSION [VM]`, or `update OLD VERSION [VM]` | switches to the NVIDIA-open image (no GPU in the VM). `update`: a PC with the published NVIDIA image of OLD, which takes the new one and goes back with `bootc rollback` ([D-486](decisions.md#d-486)) |
| `lab/image-helper-test.sh` | `IMAGE [--tree] [--only SCENARIO] [--out FILE]` | the helper `ujust tgos-updates` against the real bootc, ostree and rpm-ostree, in containers of the image (`lab/helper-harness.sh`); `evidence/M4/VERSION/helper.txt`, or `/srv/tgos-lab/build/helper-try.txt` with `--tree` or `--only` |
| `lab/beside-windows-test.sh` | `VM ESP.img stale\|clean ISO [KICKSTART-FRAGMENT]` | installation next to Windows on one disk, sharing its EFI partition (E-062) |
| `lab/proton-test.sh` | `VM OUTDIR` | Direct3D test programs under Proton, without a GPU |
| `lab/dashboard-shots.sh` | `VM OUTDIR` | pictures of the dashboard, drawn without a screen |
| `tools/base-window.sh` (no lab, no VM) | `BASE PROGRAM [ARGS]`; `OUT=DIR` | a program with a window in the real base's GTK on a virtual screen, for example `bench/dashboardperf.py`: how quickly the dashboard answers, and whether every press counts. `BASE` comes from `tools/unpack-base.py` |
| `lab/eac-service-test.sh` | `[VM]` (`tgos-iso`) | installs Epic's EAC service only; `evidence/M7/eac/eac-service-VM.txt` |
| `lab/epic-launcher-inspect.sh` | none | a look into Epic's launcher AppImage without running it; `evidence/M7/eac/epic-launcher-appimage.txt` |
| `lab/games/epic-launcher-check.sh` | `look VM OUT NAME [NOTE]`, `matrix VM OUT`; `EPIC_APPIMAGE=FILE` | what Epic's launcher says about a VM (E-068) |
| `lab/handoff-setup-test.sh` | `DATA_DIR [VM]` (`tgos-iso`) | the setup script of the hand-off stick on an installed TGOS (E-061) |

**On a real TGOS PC, not in the lab:** `lab/games/unturned-server.sh setup|start|code|log|stop|remove` and
`lab/games/unturned-client.sh SERVER-CODE [SECONDS]` (an own Unturned server with BattlEye, and the game joining it; E-065;
their logs hold the player's name and ids and are never published as they are), and `lab/suite/physical.py`
([below](#physical-validation)).

**Release and GitHub** ([below](#a-release))

| Script | Arguments | What it does, and where it writes |
|---|---|---|
| `lab/release-all.sh` | `--from SNAPSHOT [--start-at STEP] [--stages LIST]` | the whole release |
| `lab/release-build.sh` | `[--skip-tests] [--skip-nvidia]`, or `--tests-only` | step 1; `evidence/M4/VERSION/` |
| `lab/release-test.sh` | `VERSION --from SNAPSHOT [--vm VM] [--stages update,fallback,runtime,suite,leave,nvidia,nvidia-update]` | step 2; `evidence/M5/VERSION/`, `evidence/M6/tgos-dev-VERSION/` |
| `lab/release_judge.py` | `update\|negative\|fallback\|leave\|nvidia\|nvidia-update\|suite\|restarts\|stages\|build\|deployments ...` | decides each stage from the facts the scripts recorded; `update`, `nvidia` and `nvidia-update` need `--build evidence/M4/VERSION/release.txt`, which names the images that the VM has to run, and `nvidia-update` also `--published`, the digest in `release/tested-images.json` |
| `lab/record-deployments.sh` | `VM FILE` | runs a copy of `tools/deployments.py read` in a running VM and keeps its JSON in FILE (E-284); `lab/release-test.sh` and `lab/image-install-test.sh` call it |
| `lab/github-scripts-test.sh` | `[--scripts DIR] [--tools-root DIR] [--out FILE]` | runs the scripts that sign and publish on GitHub against a throw-away registry, with keys made for it, also a version signed by hand, a change of keys and a registry that gives errors; `--tools-root`: take `skopeo` from an unpacked base instead of the lab's tool image; `evidence/M4/VERSION/github-scripts.txt` |
| `lab/github-update-test.sh` | `OLD-UNATTENDED-ISO [--by-itself]`, or `--installed VM [--by-itself]` | deletes `tgos-iso`, installs the previous version in it and lets it update from GitHub's registry; with `--installed`, VM has the previous version already; `evidence/M5/VERSION/github-update.txt` |
| `lab/github-nvidia-test.sh` | `[VM]` (`tgos-iso`) | `ujust tgos-updates nvidia` from GitHub, and back; `evidence/M5/VERSION/github-nvidia.txt` |
| `lab/github-dev-test.sh` | `VM OLD [PACKAGE [BUILD [FIRST]]]` | from the tested version OLD to the newest developer build on GitHub (or to BUILD), and back, also on a PC with an added package, where the build is held by its digest; with FIRST, from that developer build to BUILD. A build with other update keys than OLD must refuse `ujust tgos-updates` with its reason and change nothing ([D-425](decisions.md#d-425)); then OLD in the boot menu is the way back; `evidence/developer-builds/BUILD.txt` |
| `lab/bazzite-switch-test.sh` | `[STOCK-UNATTENDED-ISO]` | deletes `tgos-iso`, installs a stock Bazzite in it (builds that ISO if none is given) and runs `tools/switch-from-bazzite.py` as guide §2.1 says, with a refused switch under other keys, and back with `bootc rollback`; `evidence/fixes/first-boot/bazzite-switch.txt`; its first run passed (E-147, VIRTUAL) |
| `lab/cloud/` ([README](../lab/cloud/README.md)) | see there | the same kinds of cases on a machine without KVM, for example a cloud container: PCs that run the image's real programs in namespaces and can lose their power at any moment (`soft-edge.py`, UNIT), and a whole PC in QEMU's emulation (VIRTUAL, slow); `evidence/update-recovery-edges/`; ran on 2026-12-22 (E-450, E-451) |
| `lab/small-kernel-vm.py` | `BASE [OUTPUT]` | the kernel of an unpacked base (`tools/unpack-base.py`) with Python and `tgos-kernel-guards`, and nothing else, in QEMU, without a disk or a network, once for each mode: what four kinds of programs get from the parts of the kernel that the guards close (`lab/guest/kernel-doors.py`), before, after and with parts opened again. About a minute, also without KVM; `evidence/fixes/kernel-guards/small-vm.txt` (E-542) |
| `lab/memory-guard-vm.py` | `BASE [OUTPUT]` | the same small VM with the guard of the memory (D-345), built from `image/build/memory-guard.*` for the base's kernel: who gets at whose memory before and after, and what root tries to get the guard out; it compares all 275 answers with the expected ones. About 40 seconds without KVM; `evidence/fixes/memory-guard/vm/`; VIRTUAL (E-670) |
| `lab/cloud/crash-lab.sh BASE WORK CASE` | an unpacked base image, QEMU and OVMF; no KVM | small systems with the base's kernel and systemd and TGOS's own crash programs, which crash and restart (`loop`, `shutdown`, `full`, `busy`, `hang`, `soft`; two to five minutes each) or go off by themselves (`off`; D-389), and one whose keyboard is used (`keys`, eight minutes; D-290). VIRTUAL, without SELinux. The last lines say what the case had to show, and the exit code is 1 if it did not. Whole PCs: the cases with D-250 and D-290 in `lab/edge-cases.py list` |
| `lab/edge-cases.py` | `list`, or `run --from SNAPSHOT [--installed] [--image IMAGE [--before IMAGE]] [--rounds 5] [--hours 168] [--seed N] CASE...\|p0\|all` | the edge cases for 0.9 that need a VM ([release-criteria-0.9.md](release-criteria-0.9.md)): images made from IMAGE (default `localhost/tgos:dev`) at the lab registry, `tgos-dev` reverted for each case; with `--installed` the version that the VM has is tested and no image is made; with `--before` the VM has an older version or the other edition and gets IMAGE as its update. `evidence/edge-cases-1.0/vm/CASE.txt` |
| `lab/stop-an-update.py` | `tight`, `rounds N KIND`, `restart N KIND`, `walk`, `listen`, `who`; root, inside the VM | what the case `an-update-is-stopped-while-it-is-loaded` runs in its PC: it stops an update in the moment when the kernel switches fs-verity on for its largest file, or has just been given all of it (KI-285). Not for a real PC: it fills the disk and restarts |
| `lab/long-run.py` | `part KEPT HOURS ALL_HOURS [--every 60]` | days without a restart (case 5.13) on machines that last a few hours each: at the end of a part the VM stands still, and its memory goes into a file for the next one ([Runs longer than a job](#runs-longer-than-a-job)) |
| `lab/install-cases.py` | `list`, or `run [--iso ISO] CASE...\|all` | the cases that install (3.1, 3.2, 3.3, 3.5, 5.3, 9.12, 11.10): the unchanged ISO as a USB stick in the VM `tgos-install`, which it makes anew for each case, and the answers on a second drive with the label `OEMDRV`; three more type at the installer's text mode or start the stick the old BIOS way (`text-mode-next-to-windows`, `too-little-free-space`, `started-the-old-bios-way`; [record](../evidence/fixes/installer-stops-in-time/README.md)); `evidence/edge-cases-1.0/vm/CASE.txt`, pictures of the screen beside it |
| `lab/key-cases.py` | `make STORE ROOT`, `run STORE [--from SNAPSHOT] CASE...\|all` | the cases that change the update keys (9.4 to 9.8, 9.1, 9.15, 9.16): `make` makes the signing keys and small versions on the unpacked image ROOT, `run` serves them to `tgos-dev`, which must have version `one`. The project's own keys are never used |
| `lab/github/run.sh` | `machine`, `ready TAG CASE...`, `cases CASE...` | the three scripts above on one of GitHub's machines ([The lab on GitHub's machines](#the-lab-on-githubs-machines)). LAB ONLY: it changes the machine it runs on |
| `lab/updates-back-test.sh` | `--from SNAPSHOT [IMAGE]` | reverts `tgos-dev` to SNAPSHOT (for example `m6-protected-0.1.8`; the snapshot is kept), serves two versions made from IMAGE (default `localhost/tgos:dev`, which must have `back`: 0.1.8's candidate 4 has none; GitHub's developer build has it) one after the other at one lab address, and runs `ujust tgos-updates back` in six cases: the newer version running, the daily update after it (and back while it runs), the older version starting next, the newer one started once from the boot menu, "try it once more", and the older one started from the boot menu; a seventh case restarts the VM while the daily update still runs after bootc loaded the skipped version, with rpm-ostree's service ended (E-173, D-086); an eighth publishes a third version that fails a lab-only health check, lets greenboot go back by itself and checks that the next daily update removes it again (E-087, D-036); `evidence/fixes/updates-back/lab-TAG/vm.txt` (TAG: IMAGE's); ran once on 2026-12-15 (VIRTUAL, E-170): 81 checks ok, 3 failed (case 1's line order, and KI-116 in cases 7 and 8; [record](../evidence/fixes/updates-back/README.md#the-lab-run-virtual-2026-12-15)); again on 2026-12-15 on `dev` at `ca69862` with E-178's fixes (VIRTUAL, E-201): 88 of 88 checks ([record](../evidence/fixes/updates-back/e201/README.md)) |
| `lab/rpmostree-shutdown-test.sh` | `--from SNAPSHOT [--guide] [IMAGE] [PACKAGE]` | reverts `tgos-dev` to SNAPSHOT, serves two versions made from IMAGE (default `localhost/tgos:0.1.8`) at the lab address `tgos:rpmostree-test`, layers PACKAGE (default `cowsay`) so that the daily update takes rpm-ostree's path, lets greenboot take the later version back, and then restarts the VM while the daily update holds that version loaded, up to four times until greenboot's shutdown unit names it; it watches the next two starts (KI-116, D-089) | `evidence/fixes/rpmostree-shutdown/IMAGE-TAG[-guide]/vm.txt`; ran on 2026-12-15 (VIRTUAL, E-202): 0.1.8 made the failed version the default again, `dev` at `ca69862` passed; with `--guide` it then follows the guide's way out for 0.1.8 (E-203: it worked, [record](../evidence/fixes/rpmostree-shutdown/0.1.8-guide/README.md)) ([record](../evidence/fixes/rpmostree-shutdown/README.md)) |
| `lab/layered-update-test.sh` | `VERSION [PACKAGE [TAKEBACK]]` | on `tgos-dev` from `m6-protected-0.1.7`, with PACKAGE (default `cowsay`) layered: the daily update from the lab registry's `stable` to VERSION, then `stable` goes back to 0.1.7; with TAKEBACK also to that take-back image; `evidence/M5/VERSION/layered-update/` (or `layered-update-TAKEBACK/`); ran on 2026-12-15 (VIRTUAL, E-145, E-200) |
| `lab/takeback-image.sh` | `OLD-TAG FLOOR` | builds OLD-TAG's code on its own base, dated FLOOR, and pushes it signed to the lab registry as `tgos:VERSION-floor`; `evidence/M5/takeback/OLD-TAG/`; ran on 2026-12-15 (VIRTUAL, E-200) |
| `lab/count-starts-test.sh` | `--from SNAPSHOT [IMAGE]` | reverts `tgos-dev` to SNAPSHOT, serves three versions made from IMAGE (default `localhost/tgos:dev`, which must have `tgos-failed-updates arm`) at the lab address `tgos:count-test`: one with, LAB ONLY, `systemd.unit=emergency.target` in its kargs.d, whose every start is reset from outside, and one that a lab-only health check fails; checks greenboot's count of starts with `arm` (KI-10, D-112, E-224) and the order at the shutdowns | `evidence/fixes/count-starts/lab-TAG/vm.txt` (TAG: IMAGE's); ran on 2026-12-15 (VIRTUAL, E-204): PASS, 31 checks ([record](../evidence/fixes/count-starts/vm-e204/README.md)) |
| `tools/unpack-base.py` | `FOLDER [desktop\|nvidia]` | downloads the base pinned in `lab/bases.sh` from its registry, checks every part against the digest and unpacks it (11 GB, up to 15 GB while it runs, about a minute; in FOLDER.partial until it is complete), so that a check can read or run the base's files without a PC or the lab (E-290). Links that lead out of FOLDER may arrive as plain files, and `tar` says so |
| `tools/kernel-words.py` | `ROOT` | an unpacked base: does its kernel still have the texts by which `tgos why` and the crash report know a graphics card that stopped, a full memory, a wake-up and a reset? Names each one that is gone, and ends with 1 then. A second; `compare-bases` runs it for both kernels (E-815). NVIDIA's driver isn't in the desktop base and isn't looked at |
| `tools/skips.py` | `LOG` | reads the log of a run of the unit tests with `-rs` and names every test that was left out for a reason that `tests/allowed-skips.txt` does not have ([D-487](decisions.md#d-487)) |
| `tools/newest-version.py` | `[--finished] [ROOT]` | says which of README, the guide, the help page, the notes, the checksum of the installer and the list of deployments lack the newest version ([Publishing a version](#publishing-a-version) step 10) |
| `tools/personal-data.py` | `diff` (reads `git log -p --format=fuller` or `git diff`), `files PATH...` | names personal data before it is public ([Recording results](#recording-results)) |
| `tools/tested-images.py` | `show VERSION NAME`, `keys VERSION`, `before VERSION`, `add VERSION NAME=DIGEST...`, `pcs VERSION`, `shipped`, `shipped-dev` | reads and writes `release/tested-images.json` |
| `tools/update-keys.py` | `make`, `make --one-stick`, `sign VERSION DIGEST DIGEST`, `check`, `copy` | **only the maintainer, by hand** (CONTRIBUTING.md, rule 6): the private keys for updates, on two USB sticks, or on one and in a closed file for a cloud drive. It asks at a terminal and refuses to run without one. [The guide](update-keys.md) |
| `tools/new-update-keys.py` | `[--check]` | puts the public keys of `release/update-keys.json` into the image, `data/update-source.json` and `tools/switch-from-bazzite.py`; only when each has a good proof and the source has a version number that is not published yet ([D-360](decisions.md#d-360)) |
| `tools/deployments.py` | `read [--sysroot DIR]`, `add --image NAME --release VERSION (--sysroot DIR [--deployment ID] \| --cfs-sha256 HEX)`, `verify` | reads the deployments of a system; writes `data/reference/deployments.json` ([Publishing a version](#publishing-a-version) step 4) |
| `tools/kernelmodules.py` | `read IMAGE@sha256:... \| --root DIR`, `add --image NAME [--release VERSION] (IMAGE@sha256:... \| --root DIR)`, `withdraw --kernel KERNEL [--module PATH] --reason TEXT`, `verify` | reads every kernel module of an image (registry layers checked against their digests, or a mounted build); writes `data/reference/kernel-modules.json` for K-12 ([Publishing a version](#publishing-a-version), [D-133](decisions.md#d-133)); `withdraw` marks one listed module (or a kernel's whole list) as withdrawn, with the reason ([D-134](decisions.md#d-134)) |

`lab/lib.sh` holds the helpers that every script sources; `lab/bases.sh` pins the two Bazzite bases. The bench (`bench/run.py`,
`bench/lab-prepare.sh`, `bench/lab-scratch-disk.sh`, `bench/update_reliability.sh`, `bench/valve_compat.py`) is described in
[performance.md §2](performance.md#2-running-it).

## Unit tests

The unit tests are in `tests/` and `bench/tests/`, 1,753 of them on `main` (5c9b454). GitHub runs them on every pull request and every push to
`main` (`.github/workflows/tests.yml`: Python 3.15 in the official `python` image on Debian 13, in four processes, with bash as `sh`, as on TGOS). Since E-320 it installs the
programs that tests ask for (systemd, udev, node, skopeo, xorriso and others). It fails when a test is left out for a reason that `tests/allowed-skips.txt` does not have, and so does the release build
([D-487](decisions.md#d-487)): the release build of 0.1.10 left out 25 tests because `node`, `just`, `dash` and `shasum` were missing in the lab, and passed. A new reason gets a line there, with the place where the test does run. The screens of console mode run there with a Qt from Python's index (`PySide6-Essentials`, in the version of the base's Qt; when the base moves, the number in `tests.yml` moves too), and in the lab with Fedora's. That run is a check of the code, not a release test. They also run in the release build (step 1) and by hand.

**In the lab**, in the lab shell, the release build's command (`lab/release-build.sh`):

```
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/
```

Expected: 1,748 passed, 5 skipped (`main` at 9fbe38f, which has the same tests, 2026-12-11, E-066,
[record](../evidence/fixes/real-pc/lab/README.md)). Two of the five cannot run in a container, one needs `CAP_SYS_RAWIO`, which
Protected Gaming Mode takes from every process of the PC, one needs the unpacked kernel, and one never applies. The release
build of 0.1.7 in the old lab: 1,717 passed, 1 skipped, in 112 seconds ([unit-tests.txt](../evidence/M4/0.1.7/unit-tests.txt)).

**Without the lab and without root**, on any Linux PC with Python 3 and its `cryptography` and PyYAML packages; pytest comes
from a venv. The update-source tests skip without `jq`. From the repository's root:

```
python3 -m venv --system-site-packages /tmp/tgos-venv && /tmp/tgos-venv/bin/pip install pytest
rm -rf /tmp/tgos-tests && mkdir -p /tmp/tgos-tests && git archive HEAD | tar -x -C /tmp/tgos-tests
cd /tmp/tgos-tests && PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 /tmp/tgos-venv/bin/python -m pytest -q -rs -p no:cacheprovider bench/tests tests
```

The copy keeps the checkout untouched. `git archive` takes the last commit only: to test changes that are not committed, run
the last command in the checkout itself. Expected on the development PC, which then ran TGOS 0.1.7 (`main` at 5c9b454,
2026-12-14): `1 failed, 1715 passed, 37 skipped`, in 37 seconds
([record](../evidence/handoff/unit-tests-on-the-development-pc-2026-12-14.txt)).

- The failure, `tests/test_round4_protocol.py::test_tgos_run_dir_is_ignored_without_the_testing_flag`, is the test's: it
  expects no `/run/tgos/status.json`, and a PC that runs TGOS has one. It passes in the lab. Since 0.1.8 the test no longer
  depends on that file (KI-20, E-080), so a copy of 0.1.8 or later should show no failure there; not yet run on that PC.
- The skips: 30 tests need the ISO tools (`xorriso`, `implantisomd5`, `mformat`, ...), 1 needs root, 3 need the files of
  `test-files.sh`, 1 the kernel image in the lab, 1 `CAP_SYS_RAWIO`, and 1 never applies (no GRUB command line in UKI boots).
  `-rs` prints each reason.

Show that a new test fails on the old code before it counts ([CONTRIBUTING.md](../CONTRIBUTING.md), "Prove, then claim").

**Tests that depend on timing.** A test that starts processes and compares their times can pass on a quiet PC and fail on a busy one: two
tests of `bench/vramgentle.py` failed on GitHub's runner in PR 265, which does not touch them, and the numbers of one fit a process that
got no time for 0.13 s (nobody watched the runner). PR 271 corrected them. `tools/stall.py` finds such tests. It starts a command and
stops one of its processes at random for a moment, again and again, as a busy machine does:

```
PYTHONPATH=src python3 tools/stall.py --seed 3 -- python3 -m pytest -q -p no:cacheprovider bench/tests/test_vramgentle.py
PYTHONPATH=src python3 tools/stall.py --stall 0.1,0.5 --every 0.05 --seed 3 -- python3 -m pytest ... -k 'one_test'    # harder, for one test
```

It exits with the command's own exit code and prints the number of stalls; the code is 128 + the signal's number if the command died of a
signal or if the tool itself was told to end. A run under it is a search and not a proof: another `--seed` draws other stalls, and the
same seed does not hit the same processes twice. So a failure it finds is then made to happen every time,
with one `time.sleep` at the place in question, before anything is changed. A test that is new or changed and starts processes should
pass ten seeds. What made such tests hold in PR 271 and after it: compare only clock readings of one process that come in a known order;
compare with what the stand-in processes wrote themselves and not with a rate that they are expected to keep; count looks, lines and
calls where seconds were measured; let a stand-in say that it has reached a state and wait for that; and never add a retry, a skip or
only a wider number. Whether the test or the tool is at fault is asked each time: in PR 271 one of the two failures was the tool's
([record](../evidence/fixes/vram-full/tearing/README.md)). Never use the tool on the real card test or on anything else that holds
something on the development PC: a stopped program cannot answer until it is continued. The tool continues what it stopped when it
ends, also at Ctrl+C, SIGTERM and a closed terminal. Only if the tool is killed with SIGKILL can a process stay stopped: look for state
`T` in `ps -eo pid,stat,cmd` and continue it with `kill -CONT PID`.

Four traps of such runs. A run that is started in the background (`&`, `nohup`) ignores SIGINT and SIGHUP, and tests that send these
signals to their children then fail for a reason that is not theirs. And when the shell that started it ends, the kernel hangs up on
whatever the tool holds stopped at that moment (the fourth trap): in a trial, the command died of SIGHUP 2 s after its start. Start such
a run in a session of its own, with both signals as they are by default: `setsid env --default-signal=INT,HUP python3 tools/stall.py ... &`.
Each of several runs at the same time needs a `--basetemp` of its own. After every change to the tool under test the whole file
runs under stalls again: in PR 276 a correction of the driver made a test of PR 271 depend on timing, and only such a run showed it.
And a stopped process is not in every way a process that gets no time. When a test kills a program that leads a process group of its
own while the tool holds a member of that group stopped, the kernel hangs up on the group (SIGHUP, then SIGCONT; on Linux 6.18 the
stopped member got both and the others only SIGCONT), and a program that does not handle SIGHUP ends there. On a busy machine nobody
is stopped, so this failure is the tool's and not the test's. One test failed this way in PR 276 (1 of 12 whole-file runs), and a
second one could; the stand-in balloons of both test files now live through a hang-up.

**Fuzzing.** `tests/test_fuzz_regression.py` runs a fixed number of mutated inputs through every parser, the policy and
the verifier's HTTP front end in each unit run (E-218). For a longer run of the same targets, from the repository's root:
`PYTHONPATH=src python3 evidence/fixes/parser-fuzz/campaign.py SECONDS SEED [TARGET,...]`. It exits with 1 on a finding
and saves the generator state of each finding under `/tmp/tgos-fuzz-findings/`. A parser change should get a campaign
run of a few minutes, and a new input format a target in `tests/fuzzing.py`
([record](../evidence/fixes/parser-fuzz/README.md)).

## Static checks

All of these run without root and without the lab, from the repository's root. They ran on `main` (5c9b454) on 2026-12-14
with the results shown.

| Check | Command | Expected |
|---|---|---|
| Links and heading anchors in Markdown | `python3 -I tools/linkcheck.py . README.md CONTRIBUTING.md CLAUDE.md DEVELOPMENT.md docs/*.md evidence/README.md` | last line `0 broken links` and exit status 0; a broken link gives 1 (E-221). The unit tests check the main documents with it (`tests/test_linkcheck.py`) |
| The game matrix is valid and up to date | `python3 -I bench/gen_game_matrix.py --check` | `OK: 138 games valid, docs/game-compatibility-matrix.md up to date`; exit code 1 if it is out of date |
| shim reference list | `python3 -I tools/refvalues.py verify` | `20 allowlisted shim builds`, `OK` |
| GRUB reference list | `python3 -I tools/refvalues.py verify-grub` | `3 allowlisted GRUB builds`, `OK` |
| Well-known keys | `python3 -I tools/wellknown_keys.py verify` | `13 keys, 9 Epic owners` and `OK: every SPKI and certificate pin matches; every Epic-listed owner is covered` |
| Shell syntax | `for f in lab/*.sh lab/*/*.sh lab/suite/guest/*.sh bench/*.sh .github/scripts/*.sh tools/*.sh image/build/*.sh image/files/usr/lib/dracut/modules.d/*/*.sh packaging/*/files/usr/lib/dracut/modules.d/*/*.sh; do bash -n "$f" \|\| echo "FAIL $f"; done` | no output (94 scripts at 0.1.9, 2026-12-22) |
| Personal data in a diff | the command in [CONTRIBUTING.md](../CONTRIBUTING.md), rule 4 | last line begins with `0 places`, exit status 0 |

- On 5c9b454, before the documents of the hand-off, the link check without `CLAUDE.md` gave `0 broken links`. Over every
  Markdown file in git, `python3 -I tools/linkcheck.py . $(git ls-files '*.md')`, it found 43 broken links on `dev` on
  2026-12-22, all in eight old records under `evidence/`. Records are not changed.
- After a change of `data/games/games.yaml` or `data/games/anticheat-test-environments.yaml`, run
  `python3 -I bench/gen_game_matrix.py` without `--check`: it writes `docs/game-compatibility-matrix.md`.
- To refresh the game list (E-300, [D-151](decisions.md#d-151)), from the repository's root, with network access to Steam:
  1. `python3 bench/valve_compat.py --games data/games/games.yaml --out evidence/games-refresh-DATE/valve` saves Valve's raw reports.
     `bench/gen_game_matrix.py` then names every title whose `valve` field no longer matches its newest report.
  2. `python3 bench/steam_news.py scan --games data/games/games.yaml --since DATE` lists the titles' own announcements that name Linux, Proton,
     anti-cheat, Secure Boot or a TPM. A quote taken from one goes into `evidence/games-refresh-DATE/steam-announcements.json`, and
     `python3 bench/steam_news.py check` on that file finds it again word for word.
  3. `tracker-compare.py` of the [last refresh](../evidence/games-refresh-2026-12-22/README.md) compares the list with AreWeAntiCheatYet and
     GamingOnLinux.
  4. Change the entries, their `last_reviewed` and the numbers in the documents that repeat them (search for the old count), and write the matrix.
- How the reference lists and the key store are kept: [data/reference/README.md](../data/reference/README.md),
  [evidence/keys/provenance.md](../evidence/keys/provenance.md).
- ShellCheck is installed in the lab container, but no test or release step runs it.

## Lab VMs and snapshots

**A first VM:** the [quick start](#quick-start) makes the VM `demo` from Fedora's cloud image, puts the TGOS tools on it and checks it.

**The VMs that the scripts use:**

| VM | Made by | Used by |
|---|---|---|
| `tgos-dev` | `lab/image-validate.sh create`, run for 0.1.0 ([log](../evidence/M5/tgos-dev-create.txt)) and last on 2026-12-15, with 0.1.7's code, when the empty lab was set up again ([record](../evidence/M5/0.1.8/lab-rebuild-0.1.7/README.md)). From one version to the next it goes on: each release test starts from the previous version's snapshot | the release test, the security suite's TGOS target, `lab/updates-back-test.sh` (from a snapshot) |
| `tgos-iso` | `lab/image-install-test.sh`, `lab/github-update-test.sh` and `lab/bazzite-switch-test.sh`, which delete it and install it again | steps 4 and 5 of a release, the GitHub tests, the way from stock Bazzite |
| `fc45-generic` | Fedora 45's Generic cloud image (E-005, 2026-12-01); no command for it is recorded | the security suite's default target (the Fedora prototype), `lab/xcheck-credential.sh` |

A snapshot holds the whole machine (disk, both variable stores, vTPM state) and is taken from a stopped VM:

```
bash lab/vm-stop.sh tgos-dev
bash lab/vm-snapshot.sh tgos-dev create NAME
bash lab/vm-snapshot.sh tgos-dev list
bash lab/vm-snapshot.sh tgos-dev revert NAME
```

The release test takes `m6-protected-VERSION`: the VM in Protected Gaming Mode on that version, after the update stage. The
next release starts from it (`--from`). Look into a VM with its console log (`vms/NAME/logs/serial.log`),
`python3 lab/vm-console.py` or `python3 lab/vm-display.py`.

## The lab on GitHub's machines

GitHub's machines for public repositories have `/dev/kvm`, four processors and 16 GB of memory. [.github/workflows/lab.yml](../.github/workflows/lab.yml)
runs lab cases there, so that nobody's PC is needed. It is VIRTUAL, as in the lab.

To start cases, write one line for each machine into [lab/github/request.txt](../lab/github/request.txt) on a branch `claude/...` or `wip/...`
and push it. A line is a name and the cases:

```
starts fifty-starts
tuesday updates the-worst-possible-tuesday the-memory-changes
stick installs the-stick-is-pulled-out
old-single on-0.1.8 a-single-version-that-fails-its-check
keys keys all
```

| First word after the name | What the machine makes ready |
|---|---|
| none | a PC with the newest developer build (`tgos-dev:latest`), installed on a disk with `bootc install`, and two starts |
| `updates` | the same, and a registry with versions made from that image, for the cases that load an update |
| `installs` | the installer ISO, built from the newest developer build with `lab/image-iso.sh` |
| `installs-on-this-build` | an installer made from the whole image, built on the machine from the branch |
| `installs-VERSION` | the published installer of that version, checked against the SHA-256 in `release/` |
| `installs-VERSION-of-run-ID` | the same before it is published: the installer that the release run with that number keeps for two weeks |
| `on-VERSION` | a PC with that published version |
| `on-dev-gCOMMIT` | a PC with the developer build of that commit (`g` and seven digits); `updates` may follow |
| `on-this-checkout` | a PC with the newest developer build and this branch's own files over it (`lab/github/this-checkout.sh`), for a change that has no build yet; `updates` may follow. What the branch takes away from the image stays in it, so it does not replace a run on the real build |
| `published-VERSION` (alone, no cases after it) | a PC with that published version, which then uses GitHub's real registry: `lab/github-update-test.sh` and `lab/github-nvidia-test.sh`, step 7 of [Publishing a version](#publishing-a-version). The branch must have the version that `stable` gives |
| `developer-VERSION [PACKAGE [BUILD [FIRST]]]` (alone, no cases after it) | a PC with that published version, which goes to the newest developer build in GitHub's real registry and back: `lab/github-dev-test.sh`, the look at a [developer build](#developer-builds) before the development PC gets it. With PACKAGE, that Fedora package is added to the PC first. With BUILD, that build and not the newest; with FIRST, another build runs before it |
| `on-this-build` | a PC with the whole image, built on that machine from this branch on the desktop base of `lab/bases.sh`, which comes in with Universal Blue's signature only: for a new base, before it is on `dev`. The digest differs from GitHub's build |
| `memory` | no PC: a small VM with the Bazzite base's kernel that runs out of memory while stand-ins for a game and the desktop draw frames, for each `SCENARIO.SETTING` that follows ([bench/memshort/run.py](../bench/memshort/run.py)) |
| `kernel-layer [ROUNDS]` | no PC: a small VM with the base's kernel whose code is sealed from outside, or whose changes are checked one by one, while a stand-in for a broken-into kernel tries to change it, and what that costs ([lab/kernel-layer/run.py](../lab/kernel-layer/run.py), E-571, E-573, E-575) |
| `kernel-layer-whole [audit] [seal] [check]` | a PC with the newest developer build, whose kernel is watched, sealed or checked from outside while ordinary things are done ([lab/kernel-layer/whole.py](../lab/kernel-layer/whole.py), E-572, E-576) |
| `to-this-build` | a PC with the newest developer build, and a registry with the image built from this branch, for the cases marked `--before`: the update across a change of the base |
| `to-this-build-from-VERSION` | the same, but the PC has that published version: the update of a PC that skipped the versions between |
| `compare-bases VERSION` | no PC: the two Bazzite bases of that version against those of this branch (`lab/compare-bases/`); the output is in the log, packed |
| `keys` | a PC whose update keys were made on that machine |
| `release-stages OLD STAGE... [broken-service]` (alone, no cases after it) | the VM of a release run: both images of this branch, built on that machine, and those stages of `lab/release-test.sh` from the published version OLD. For a change to the release run itself, before the next release needs it. With `broken-service` last, the updated PC then gets a service that fails at each start, and the stage `runtime` has to refuse it (`lab/github/release-run.sh rehearse`). It is no release run and records nothing for one |
| `release-tests` (alone) | no PC: the unit tests as step 1 of a release runs them, with the rule for tests that were left out, and the publishing scripts with the real `skopeo` |
| `from-VERSION`, `from-nvidia` | a PC with that published version, or with the newest developer build of the NVIDIA edition, and a registry with versions made from it and from the newest developer build, for the cases that `lab/edge-cases.py list` marks `--before` |

A machine needs 15 to 25 minutes until its first case and is ended after 355 minutes. At most ten run at once: the project's other checks
need machines too. Each case's output stands at the end of the job's log, pictures as base64 text. Nothing is uploaded, signed or
published, and the workflow has no secrets and read access only. The PC in the VM is made in the way that the cloud lab uses
(`lab/cloud/install-disk.sh`), so it did not go through Anaconda, except in the `installs` cases. Before a branch is merged,
`request.txt` goes back to its comments only.

### The release run on GitHub's machines

Used for 0.1.10: the third candidate passed every step on 2026-12-23, in 2 hours and 25 minutes (E-506), and the fourth, which is released, in 3 hours and 25 minutes on a slower machine (E-509). The first two candidates stopped, one at a fault in a lab test (E-502) and one at a wrong entry in a list (E-505).

[.github/workflows/lab-release.yml](../.github/workflows/lab-release.yml) makes [the whole release run](#a-release) on one of these machines, in the
same container that the lab has on a PC (`lab/host-container.sh`), so nobody's PC is needed for it. One line with the version before in
[lab/github/release.txt](../lab/github/release.txt), pushed on a branch `release/...` or `wip/...`, starts it:

```
0.1.9
```

[lab/github/release-run.sh](../lab/github/release-run.sh) builds the container, installs the published image of that version on `tgos-dev` (by its digest in
`release/tested-images.json`), waits until its files have fs-verity and `tgos status` says `met_on_virtual_tpm`, takes the snapshot `m6-protected-VERSION`, and
runs `lab/release-all.sh` from it. The lab's keys are made there and go with the machine. A second machine builds the same version, installs it, and runs the three tests
that otherwise follow the run in the same VM: `lab/count-starts-test.sh`, `lab/updates-back-test.sh` and `lab/rpmostree-shutdown-test.sh`.
The line `after rpmostree-shutdown-test` (or another of the three, or several) starts only this second machine with that test. It is for a test that gave no answer; the image
is built again, and its id shows that it is the same.
`after security-suite` runs the whole [security suite](#the-security-suite) on such a build and nothing else, for a change to the suite itself, or to what the verifier asks for. The verifier then takes its lists out of the image, because only they name an unreleased initrd. First used on 2026-12-24
([record](../evidence/fixes/security-suite/README.md)): it found two faults of the lab, and one of them, a record that the suite's own agent left out, would have stopped the next release run.
A change to the stages of step 2 is tried with the line `NAME release-stages OLD STAGE...` in `lab/github/request.txt` ([the lab on GitHub's machines](#the-lab-on-githubs-machines)).
Three artifacts stay for two weeks:

| Artifact | What it holds |
|---|---|
| `records-run`, `records-after` | `evidence.tar.zst`, every file of the repository that the run made or changed (`evidence/`, `release/tested-images.json`); `deleted.txt`, those that it took away, mostly records of an earlier candidate; `lab-logs.tar.zst`, the logs of the VMs and builds, also of a run that stopped |
| `installer` | the installer for users in parts of less than 2 GiB, with its SHA-256; only of a run in which every step passed |

Then:

1. Unpack `evidence.tar.zst` of both parts in a checkout of the same commit, delete the files that `deleted.txt` names, look at the records, scan them for personal
   data ([recording results](#recording-results)), and commit them.
2. Compare the image id of the three tests' `vm.txt` with the desktop image's in `evidence/M4/VERSION/release.txt`. It must be the same, because both machines build the same
   commit. Another id means that the tests ran on another image than the one that is released.
3. Put the installer together: `cat NAME.part* >NAME && sha256sum -c NAME.sha256`.
4. Before the branch is merged, `release.txt` goes back to its comments only.

The installers' packages (Fedora) and Proton (GitHub and Valve) are downloaded during the run. Both are tried up to three times when a download was refused, because one file
would cost the whole run **[UNTESTED]** in a real run. A build that failed for another reason and a test that ran are never repeated. A run that stopped begins again from the start, on a new machine: "Re-run" on GitHub takes the same commit, and a push with a fix must also change `release.txt`.

What is different from a run in the lab:

- `m6-protected-VERSION` is the published image installed anew, not a PC that came to that version by updates. The update of a PC with a longer history is what the 1.0 cases
  `from-VERSION` and the development PC show.
- Nothing stays behind for later: no `…-LAB-unattended.iso`, no snapshot of the new version, no frozen code under `/srv/tgos-lab/snap/`, no image in the lab's storage. A step
  that needs one of them ([publishing a version](#publishing-a-version), step 7, takes the ISO and the frozen code's verifier) makes it again from a worktree of the tag
  **[UNTESTED]**: `lab/verifier-start.sh 8080`; the published image, pulled by its digest and tagged `localhost/tgos:VERSION`, then
  `lab/image-iso.sh --iso-unattended --image localhost/tgos:VERSION`; the VM and its snapshot as [in an empty lab](#in-an-empty-lab).

### Runs longer than a job

GitHub ends a job after six hours. [.github/workflows/lab-long.yml](../.github/workflows/lab-long.yml) carries a VM from one machine to the next:
at the end of a part QEMU stops it and writes its memory into a file, and the next part goes on with that file and the disk. The system in
the VM sees no sleep and no restart. Its clock stands still in between, so only the hours in which it runs are counted, and the lab sets the
PC's time of day right after each move. A move between two real machines of different age or maker would not work: the VM gets a processor of
one kind (`EPYC-Rome`) that GitHub's AMD machines can all give, and a part that gets one of GitHub's Intel machines ends at once and leaves the state for the next one.

One line in [lab/github/long.txt](../lab/github/long.txt) starts it: the kind, all hours, the hours of one part, and the minutes between two looks (60
if left out).

```
pc 168 5.2
prompt 12 5
```

`pc` is a PC with its desktop open that is not restarted (`lab/long-run.py`), `prompt` the disk's password prompt that nobody answers
(`evidence/edge-cases-1.0/tools/password_prompt.py`). The states are artifacts of the run. They are deleted after a day (the disk as installed after ten)
and hold the published developer build and keys that were made for this one VM. The last part's log has the whole result. A PC that ends or
hangs in the middle ends the run as failed, and so does a failed check in a part whose state cannot be kept; only a machine that could not begin or go on is replaced by the next one.

## The image and the ISOs

What goes into the image and why: [image/README.md](../image/README.md). How it is built:

1. **The version.** It stands in `src/tgos/__init__.py` (`__version__`) and in `image/Containerfile` (`ARG TGOS_VERSION`,
   `ARG TGOS_IMAGE_VERSION` and `ARG TGOS_RELEASED`, the release date), as commit 516ff97 set them for 0.1.7.
   `lab/image-build.sh` reads the version from `src/tgos/__init__.py`; `lab/release-build.sh` stops if the Containerfile
   names another one.
2. **The base**, pinned by digest. Both digests stand only in `lab/bases.sh` (`DESKTOP_BASE`, `NVIDIA_BASE`).
   `lab/image-build.sh` takes the desktop base from there unless `--base` names another, and builds only from a base with
   Universal Blue's signature. `BASE_IMAGE` in `image/Containerfile` has no default.
3. **The image**, in the lab shell:

   ```
   bash lab/image-build.sh --evidence DIR [--repro-check]
   ```

   It builds `localhost/tgos:dev` from a copy of `image/`, `src/tgos`, `data/` and `packaging/`, with `--network=none`, a fixed
   `SOURCE_DATE_EPOCH` and `--rewrite-timestamp`. Before the build it fetches the packages that the compile step for the look's plugins needs, about 75 MB
   ([the compiled parts](../packaging/look/README.md#the-compiled-parts)); they stay in `/srv/tgos-lab/build/fetched` for the next time.
   After the build `packaging/look/try-windows.py` opens, moves and closes windows in the new image's own KWin, for about half a minute (`windows.txt` in the evidence folder); an image whose windows fail
   is not given out. It needs the kernel's `/dev/udmabuf`; without it the build says that the windows were not tried, and `lab/release_judge.py` refuses such an image. `--repro-check` builds it again without cache under a second tag and
   compares the image ids. Without `--evidence DIR` it replaces the records in `evidence/M4`. A missing base is pulled first.
   In the release build of 0.1.7 the build itself took 34 seconds for the desktop image and 38 for the NVIDIA image
   ([desktop](../evidence/M4/0.1.7/desktop/image-build.txt), [NVIDIA](../evidence/M4/0.1.7/nvidia-open/image-build.txt)).
4. **The media**, from that image:

   ```
   EVID=DIR bash lab/image-iso.sh --all
   ```

   `--qcow2`, `--iso` and `--iso-unattended` build one each; `--image REF` takes another image than `localhost/tgos:dev`. The
   files go to `/srv/tgos-lab/images/tgos/`, named with the image version, for example
   `tgos-45.20261125-tgos.0.1.7-x86_64-installer.iso`: `…-LAB.qcow2` (for lab VMs), `…-installer.iso` (the one for users)
   and `…-LAB-unattended.iso`, each with a `.sha256` file. **Never start a PC from the `LAB-unattended` ISO:** it wipes the
   disk without asking ([image/README.md](../image/README.md#installation-media)). After each ISO build every RPM that
   bootc-image-builder fetched is checked with Fedora 45's key; the script fails otherwise. Since E-270 (in
   0.1.9) the ISO builds read bootc-image-builder's definitions from `image/installer/bib-defs`, which add Fedora's graphics
   firmware and, since E-272, MediaTek's Wi-Fi firmware to the installer ([D-114](decisions.md#d-114)). Each ISO build then stops, and its ISO is renamed
   `*.FAILED-firmware-check`, unless the build's log says that the folder was read and `tools/installer-firmware-check.py` finds
   the firmware in the ISO's initrd and install.img. That check needs `unsquashfs` and writes `installer-firmware-NAME.txt` and
   `bib-defs-NAME.sha256` into the evidence folder. When the pinned bootc-image-builder changes, the folder must change with it
   (its README). `BIB_CPUS` (default `0-9`) limits
   the CPUs of the build, because each compressor thread needs memory. The two ISOs of 0.1.7 took 10 minutes with
   `BIB_CPUS=0-15` ([log](../evidence/M5/0.1.7/release-run.log), step 3).
5. **The installer for users.** Git keeps only its checksum: copy `…-installer.iso` and its `.sha256` file to `release/` by
   hand, and commit the `.sha256` file (`.gitignore` leaves out `release/*.iso`).

Both scripts run in every release, each with a folder of its own for the evidence and with the options in
[the steps](#the-steps); the last time was 2026-12-15, for 0.1.8, in the container lab (E-144,
[artifacts.txt](../evidence/M4/0.1.8/iso/artifacts.txt)). A release builds only the two ISOs; the three media of 0.1.0 were
built one after the other on 2026-12-03 ([artifacts.txt](../evidence/M4/artifacts.txt)). In the container lab,
`lab/image-build.sh` built 0.1.7 from its tag on 2026-12-11 with the release's image id `fee3ac3c...` (E-066).

## The security suite

The suite (`tests/system/securitysuite`, 35 tests) boots one lab VM in many configurations and shows, for every violated
requirement, which check rejects it. Its options, phases and result format:
[tests/system/README.md](../tests/system/README.md). A release runs it on `tgos-dev` (step 2, stage `suite`):

```
bash lab/suite/run-suite.sh --target tgos-bootc --vm tgos-dev --out evidence/M6/tgos-dev-VERSION --revert-to m6-protected-VERSION
```

Last run: 2026-12-15 in the release run of 0.1.8 (container lab, E-144): 30 pass, 5 cannot run in a VM lab, in about 10
minutes ([report](../evidence/M6/tgos-dev-0.1.8/security-report.md), [log](../evidence/M5/0.1.8/suite.log)). In a release
`lab/release_judge.py suite` wants a result for each of the 35 names, no failure, no error, and no passed test that left a part of its
attack out ([D-370](decisions.md#d-370)). By hand, take a
snapshot of the stopped VM first and give `--revert-to` that name (the suite reverts the VM to it at the end) and `--out` a
new folder: the default `--out` is `evidence/M6`, whose files are records of the Fedora prototype. The script needs root; the
lab shell is root.

## A release

### Before the run

- The version is raised ([above](#the-image-and-the-isos)). Otherwise the run replaces the evidence of the last version.
- `tgos-dev` has the snapshot of the previous version, `m6-protected-PREVIOUS`. The run reverts `tgos-dev` to it, and it
  deletes and installs `tgos-iso` again: nothing else may use these two VMs.
- Note the commit that the run starts from: it goes into the experiment's row. The log of 0.1.7 names none, because the run
  started from a worktree that the lab's git could not read; E-057 names it (d1f3d5d).
- The TPM makers' revocation lists are added again with `tools/tpm_roots.py add-crl`
  ([data/tpm-roots/README.md](../data/tpm-roots/README.md)). No release script does it.

### The run

On one of GitHub's machines ([how](#the-release-run-on-githubs-machines)), or in the lab shell, for the version after 0.1.8:

```
bash lab/release-all.sh --from m6-protected-0.1.8
```

It stops at the first failed step. It writes no log of the whole run: keep its output as `evidence/M5/VERSION/release-run.log`,
as for [0.1.6](../evidence/M5/0.1.6/release-run.log) and [0.1.7](../evidence/M5/0.1.7/release-run.log). In those logs the
line `##### TIME start: release-all.sh ... (commit ...)` and the last line, `##### chain exit 0`, come from the person who ran
it in the lab; on GitHub's machines `lab/github/release-run.sh` writes the file and both lines.

### The steps

| Step | Script | What it does | Evidence | 0.1.7 |
|---|---|---|---|---|
| 1 | `lab/release-build.sh` | the lab registry started; the unit tests; the code frozen under `/srv/tgos-lab/snap/release-VERSION` and the lab verifier restarted from it; both images, without cache, the desktop image built twice with the same image id; the update helper's test; the test of the publishing scripts; both images published to the lab registry, signed with the lab's update key | `evidence/M4/VERSION/` | 9 min |
| 2 | `lab/release-test.sh` | on `tgos-dev`: the signed update, refusal of unsigned and foreign-signed images, rollback and roll-forward; an update that does not come up; no service that systemd starts again and again, five minutes into a protected start (`restarts.txt`, E-285); runtime enforcement; the security suite; leaving TGOS for Bazzite and back; the NVIDIA-open image, and the update of a PC with the last version's NVIDIA edition to it and back ([D-486](decisions.md#d-486)). Every start of the new version in these stages fails its stage when a service of the system has failed, and so do the starts of the version before after the rollback ([D-485](decisions.md#d-485)). Each deployment's `.ostree.cfs` digest for K-11 (`deployments-update.json`, `deployments-nvidia.json`). Takes the snapshot `m6-protected-VERSION` and records which images passed (`release-test-passed.txt`) | `evidence/M5/VERSION/`, `evidence/M6/tgos-dev-VERSION/` | 45 min |
| 3 | `lab/image-iso.sh` | the installer ISO and the LAB-unattended ISO | `evidence/M4/VERSION/iso/` | 10 min |
| 4 | `lab/image-install-test.sh` | `tgos-iso` installed from the unattended ISO, with the real MokManager step; the installation judged in `judged-install.txt`; its deployment's digest (`iso/deployments.json`), no failed service of the system after its first start and at the end of the test (D-485), and all three reads judged in `deployments.txt` (one booted deployment of the release in each, the installation's digest equal to the updated VM's) | `evidence/M5/VERSION/iso/`, `evidence/M5/VERSION/deployments.txt` | 13 min |
| 5 | `lab/proton-test.sh`, `lab/dashboard-shots.sh` | on that installation, in Protected Gaming Mode and in General mode: no failed service of the system (D-485), the Proton tests, and 24 pictures of the dashboard in each mode (16 before the simple view, D-325) | `evidence/M7/proton-tgos-VERSION/`, `evidence/dashboard/screens/tgos-VERSION-protected/` and `-general/` | 2 min |
| 6 | `tools/tested-images.py add` | the digests of both images, checked against step 1, step 2 and the image in the installer, written into `release/tested-images.json` | `release/tested-images.json` | 2 min |

The times are those of 0.1.7, on 2026-12-10 from 09:14 to 10:35, 81 minutes, in the old lab with 16 GB of memory and
`BIB_CPUS=0-15` ([log](../evidence/M5/0.1.7/release-run.log)). 0.1.6 took 85 minutes
([log](../evidence/M5/0.1.6/release-run.log)) and 0.1.4 70 minutes (E-050). In the container lab, with an 8 GB memory limit,
0.1.8's run passed every step in 104 minutes (E-144, [log](../evidence/M5/0.1.8/release-run.log)).

### Continue after a failed step

After fixing the cause, the same version can continue at step 2, 3, 4 or 5, but only without a new build:

```
bash lab/release-all.sh --from m6-protected-0.1.8 --start-at 2
bash lab/release-all.sh --start-at STEP          # STEP 3, 4 or 5
```

- After any change under `image/`, `src/`, `data/` or `packaging/`, or to `lab/image-build.sh`, `lab/lib.sh`, `lab/bases.sh`
  or `lab/ublue-os.pub` (GitHub's build runs them too), or to `lab/helper-harness.sh` or `lab/image-helper-test.sh`, start again at step 1.
- `--from` is needed when the run starts at step 1 or 2. At step 2 the images must be those of step 1's record; from step 3 on
  they must also be the ones that passed step 2.
- When one stage of step 2 failed because of a fault of the test itself, `--start-at 2 --stages suite` (or another list of
  stages) runs only that stage again, on the same images. Step 2 has then passed when the last run of every stage on this build
  passed: `lab/release_judge.py stages` reads all runs in `evidence/M5/VERSION/summary.txt` and writes `judged-stages.txt`. A run counts
  when it began after the build, and a stage after `update` only on the VM whose `update` ran last. Say in the
  release record which stage ran twice, and why. A stage that failed because of the image needs a new image, so step 1. After
  `update` has run again, the stages after it have to run again too (they start from its snapshot). The suite's earlier results are
  kept in `evidence/M6/VM-VERSION-earlier-N/`.
- A build made with `lab/release-build.sh --skip-tests` cannot be continued: `release.txt` has to name the unit tests that passed.
- A continuation starts the lab registry again, and the verifier from the code that step 1 froze.
- The judgment of the installation and steps 5 and 6 run in every continuation.

Continuations ran for 0.1.3 (`--start-at 5`, E-048) and 0.1.5 (`--start-at 4`, [log](../evidence/M5/0.1.5/release-run.log),
line 204). The checks of the images above came later, with the reviews of 0.1.6 and 0.1.7, and have not run in a continuation
**[UNTESTED]**.

### In an empty lab

An empty lab has no `tgos-dev`. Before the version is raised, build the current version and make the VM and its snapshot:

```
bash lab/image-build.sh
bash lab/image-iso.sh --qcow2
bash lab/image-validate.sh create
bash lab/vm-snapshot.sh tgos-dev create m6-protected-VERSION
```

It ran once this way on 2026-12-15, with the code and lab scripts of `v0.1.7` (VIRTUAL,
[record](../evidence/M5/0.1.8/lab-rebuild-0.1.7/README.md)); not with the current ones **[UNTESTED]**. The first two write
their records to `evidence/M4`, `lab/image-validate.sh` to `evidence/M5`.

## Publishing on GitHub

The images are published by one workflow, [.github/workflows/image.yml](../.github/workflows/image.yml), with its scripts in
`.github/scripts/`. GitHub builds both images again, compares each digest with `release/tested-images.json`, and signs only
those digests. The images are at `ghcr.io/OWNER/tgos` and `ghcr.io/OWNER/tgos-nvidia`; OWNER is the project's GitHub account
(`data/update-source.json`).

### What starts what

| Event | Jobs | Result |
|---|---|---|
| a pushed tag `vX.Y.Z` | `build tgos`, `build tgos-nvidia`: each image built and compared; it must equal the tested digest, or nothing is published; uploaded unsigned as `NAME:build-RUN`. Then `sign and publish`: signs exactly the tested digests as `NAME:VERSION`, and checks that the PCs of this version and of every version before accept the signature, and that another key is refused. A version that ships other keys than 0.1.10 must be signed by hand first ([D-360](decisions.md#d-360), [step 3](#publishing-a-version)): until `release/signatures/VERSION.json` is on `dev`, the job stops and says so | `tgos:VERSION`, `tgos-nvidia:VERSION`, signed. No PC follows them yet |
| "Run workflow" by hand with `version` | `give VERSION to all PCs`: for each image, that a PC without a login can read it, that it is the tested digest, and that its signature is accepted with that version's keys and with those of the version that `stable` gives now (going back past a change of keys only warns, D-360). It stops for every earlier version whose PCs refuse it, unless the signatures file names that version or this is the way back from a later one; then it warns. A lower number than the one that `stable` gives needs that one in the field `back_from`; a commit that does not know that version, a registry that does not say what `stable` gives, and "Re-run" on an old run move nothing ([D-488](decisions.md#d-488)). Then both are copied to `:stable` | every installed PC takes it with its daily update |
| "Run workflow" by hand without `version` | `build tgos`, `build tgos-nvidia`: built and compared, nothing uploaded | a trial build |
| a push to `dev` | the builds, uploaded unsigned as `NAME-dev:build-RUN`; then `publish the developer build`: signed as `NAME-dev:latest` and `NAME-dev:gCOMMIT`, when the commit is still the newest of `dev`: "Re-run" on an older run publishes nothing (D-488; a run from before 2026-12-29 still does, KI-581) | developer builds, untested |
| a pull request into `dev` or `main` from a branch of this repository that changes the image (`image/`, `src/`, `data/`, `packaging/`, the build scripts) | `.github/workflows/image-check.yml`: `build tgos`, `build tgos-nvidia` with every check of the image build (`rollback-check.py`, `udev-check.py`, ...), read access only, no secret, nothing uploaded (since 2026-12-15, E-133). In the desktop image it then opens the dashboard's window on a virtual screen and uses it (`.github/scripts/window.sh` with `bench/dashboardperf.py`, E-981), and uses the screens of console mode with the image's own Qt and opens each of its pages with KDE's own parts (`.github/scripts/console.sh` with `lab/console/screens.py`) | a pull request whose image does not build, or whose window loses a press or stands still for too long, shows a failed check |
| a pull request that is opened, pushed to or whose title or text is edited | `.github/workflows/pull-request-text.yml`: its title and text must not link to a chat with an AI tool or carry its id ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 4), read with `tools/chatlinks.py`; read access only, no secret | a failed check until the text is corrected, and a warning when a commit message has such a link |
| a push to a branch `release/...` (a candidate for a release, pinned at a commit of `dev` for the lab's release run) | `.github/workflows/image-check.yml`: the same two builds with every check, built as the tag will be (build id `release`, not `dev-g...`), read access only, no secret, nothing uploaded (since 2026-12-15) | the candidate's GitHub build; a later push to `dev` cannot cancel it, so `dev` need not be held still while it runs |
| a push to a branch `claude/...` or `wip/...` that changes `lab/github/request.txt` | `.github/workflows/lab.yml`: one machine for each line, with a TGOS PC in a VM ([The lab on GitHub's machines](#the-lab-on-githubs-machines)); read access only, no secret, nothing uploaded | the cases' output in the log |
| a push to a branch `release/...` or `wip/...` that changes `lab/github/release.txt` | `.github/workflows/lab-release.yml`: the whole release run and the tests after it, on two machines ([the release run](#the-release-run-on-githubs-machines)); read access only, no secret | the records and the installer, two weeks |
| a push to any other branch, a pull request from a fork | nothing | |

Runs for tags and runs by hand go one at a time. Pushes to `dev` have a group of their own, in which a newer push cancels
the run of an older one. The image checks have a group for each pull request and each `release/...` branch, in which a newer
push to the same one replaces its run. There are two secrets. `TGOS_SIGNING_KEY` (its first line the passphrase, then the private key) is used
by `sign and publish` and by `publish the developer build`. `TGOS_DEV_SIGNING_KEY` is for the developer builds only
([D-360](decisions.md#d-360)). `TGOS_SIGNING_KEY` stays for good: it signs for PCs with 0.1.6 to 0.1.10, which accept the first two keys only ([D-363](decisions.md#d-363)). Never delete, rename or replace it. Both are the maintainer's ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 6). Which key is where, and what to
do if one is lost or stolen, is in [update-keys.md](update-keys.md). The settings of the repository since 2026-12-11: `main` cannot be
deleted or rewritten, version tags can never be moved or deleted, workflows may use only GitHub's own actions, pinned by
commit, and the default token reads only. No rule requires a pull request
([record](../evidence/M4/0.1.7/github-protections-2026-12-11.txt)).

### Publishing a version

As for 0.1.7 on 2026-12-10 ([record](../evidence/M4/0.1.7/github-publish.txt), E-059):

The machine that runs `tools/bootfiles.py add` or `read` (with `--root` or `--registry`) needs Python's zstd module
(`compression.zstd` in Python 3.14, or `backports.zstd`) or the `zstd` command. Since E-371 ([D-132](decisions.md#d-132)) the tool
unpacks each kernel to compare its config file with the config inside it. Without either, it names the kernel's problem
"neither Python's zstd module nor the zstd program is here" and adds nothing. `--registry` already needed the `zstd` command for Bazzite's layers.

Before the release run builds its images, the list `data/reference/boot-files.json` must name the version for both images,
because the list is inside the image and the unit tests of step 1 check it
(`test_every_tested_release_is_listed_for_both_images`). The commands of [Changing the base](#changing-the-base) add nothing to it: a kernel that is new is named in `data/reference/base-kernels.json` for the build ([D-572](decisions.md#d-572)), and a kernel that is listed needs
nothing ([D-571](decisions.md#d-571)). The version is named by the entries from a lab build, below; that `add` also takes the kernel's name out of `base-kernels.json`, so commit both files. Step 4 then
reads the published images: "listed already" shows that they hold the listed files, and "new entry" that they do not, which
must be explained before `stable` moves.

Since [D-115](decisions.md#d-115) the images carry TGOS's own initramfs, and the base's image does not show it. So the
version's entries come from a lab build of the release commit: build both images once (`lab/image-build.sh`), mount each
(`podman image mount`), and run `add --image tgos --release VERSION --base DESKTOP_BASE --root MOUNTED_ROOT` and the same for
`tgos-nvidia`. Commit the list, then build the release images from that commit. Lab builds of one commit gave the same
initramfs (E-231: three of the desktop image, two of the NVIDIA image; GitHub's runners not shown), so the release images should hold the listed file, and the build adds no
entry of its own (`image build ...`, image/build/build.sh section 8b), because the list already holds it.
The initramfs holds the version number (`TGOS_VERSION` in its `usr/lib/initrd-release`), so a build from before the number was
raised has another one. The first list of 0.1.10 came from such a build, and its release run failed at K-10 (E-505). A developer
build on GitHub of a commit that has the number serves as well as a lab build (`--registry ghcr.io/OWNER/tgos-dev@sha256:...`).
`lab/release_judge.py` `judge_build` accepts the changed initramfs only when the image's file has the digest that the build
recorded. Since E-505 the release run (`--release`) also refuses an image that had to add an entry of its own; a developer
build may, because its initramfs can be newer than the last release's. First done for 0.1.9: the published images hold the listed files ("listed already", E-491).

The same lab builds give the version's kernel modules for check K-12 ([D-133](decisions.md#d-133), E-374), which
`data/reference/kernel-modules.json` lists per kernel: run `python3 -I tools/kernelmodules.py add --image tgos --release
VERSION --root MOUNTED_ROOT`, the same for `tgos-nvidia`, then `python3 -I tools/kernelmodules.py verify`, and commit the
list with the boot-file entries. TGOS's build writes only the initramfs under `/usr/lib/modules`, so a rebuild of the
commit holds the same module files. After step 4, reading each published image again (`add --image tgos --release VERSION
ghcr.io/OWNER/tgos@sha256:...`) records it under `sources` and must find no new digest. On an unchanged kernel and base the
list already holds every module, and `add` only names the release. Without a list for its kernel, K-12 says `unknown`; it
is not counted. First done for 0.1.9, on the kernel of 0.1.8: no new digest (E-491); the 7.3.6 list had been read from the published 0.1.8
images (E-374).

When a module of a published kernel turns out to have a flaw, withdraw it rather than delete it: `python3 -I
tools/kernelmodules.py withdraw --kernel KERNEL --module PATH --reason "CVE-... : what it allows"`, with PATH as the list names
it, then `verify`. It withdraws the digests the path has in the list then; a fixed build that `add` lists later is not
withdrawn. K-12 names the module and the reason wherever a start read it ([D-134](decisions.md#d-134)). Commit it to `dev`
and `main`: a verifier acts on it once its own list has it, and a PC's `tgos status` with its next update.

The notes, `release/notes-VERSION.md`, name the hardware that nothing was shown on, as the criteria for [0.9](release-criteria-0.9.md) and
[1.0](release-criteria-1.0.md) promise. For the versions after 0.1.10 `tests/test_release_notes.py` wants this paragraph on one line:

> **Not shown on real hardware:** the NVIDIA edition with an NVIDIA card, PCs with an AMD processor, PCs with a separate TPM chip.

They are the rows of the [equipment matrix](physical-validation.md#equipment-matrix-minimum) without a record of a real PC. When one gets its first record, take
it out here, in the test's `KINDS` and in the next notes.

Notes that are written before the release run have `{{...}}` where the run gives the answer: the results, the size of the ISO and its SHA-256. The same test refuses such a place once the
version is in `release/tested-images.json`.

1. Commit the evidence of the release run, `release/tested-images.json` (for 0.1.7: 09bf0bb), the notes `release/notes-VERSION.md`, and the checksum of the installer for people, `release/ISO.sha256`
   ([The image and the ISOs](#the-image-and-the-isos), item 5; after a run on GitHub's machines it is in the artifact `installer`). Add the version to `known` in `tests/test_boot_files.py`, which names by hand what is out. README.md, the guide and the help page go on naming
   the version before until step 10, and the unit tests accept that. From then until the tag is
   pushed, change nothing that goes into the images or their build (`image/`, `src/`, `data/`, `packaging/`,
   `lab/image-build.sh`, `lab/lib.sh`, `lab/bases.sh`, `lab/ublue-os.pub`): GitHub must build exactly what the lab tested.
   Wait for its unit tests to pass. `tests.yml` runs them only for a pull request, so a release line needs one, for example from
   the records' branch into the candidate's own branch, closed without a merge when the tag is there. They fail when the version's kernel has not been examined
   ([Changing the base](#changing-the-base), [D-127](decisions.md#d-127)).
2. If you want, a trial build first: "Run workflow" without a version. Last done for 0.1.6, run 48471839540, with the same
   two digests ([record](../evidence/M4/0.1.6/github-publish.txt), line 44).
3. Tag that commit and push the tag:

   ```
   git tag vVERSION
   git push origin vVERSION
   ```

   For 0.1.7, run 48599177880 signed both images; its jobs' lines run from 16:57 to 17:13 UTC. The tags of 0.1.6 and 0.1.7 were
   each moved once, to a commit that fixed the publishing scripts or the workflow (E-054, E-059). That is no longer possible:
   a fault in the tagged commit now needs a new commit and a new version. The notes of the version with the fault then say that it is withdrawn, as [below](#a-withdrawn-version), because it never came out.

   **From the first version with new keys on ([D-360](decisions.md#d-360)):** (**[UNTESTED]** with a real version) the job `sign and publish` stops, because the version is
   not signed yet. Give the maintainer both whole digests: the lines `tgos=sha256:...` and `tgos-nvidia=sha256:...` at the end of the release run's log, below "6. the digests for GitHub". Take them on the PC that ran it,
   noted before the push; after a run on GitHub's machines there is no source apart from GitHub ([what that means](update-keys.md#at-every-release-sign-it)). The maintainer runs `sign` from
   the working stick ([guide](update-keys.md#at-every-release-sign-it)). Commit the `VERSION.json` it wrote to `release/signatures/` on `dev`, and start
   "Re-run failed jobs" on the tag's run.
4. Merge the tag into `dev` ([branches](#branches)): the unit tests there compare the lists of this step with the version's records. In the same pull request raise the number on `dev` to the next version's, unless it is higher already ([D-425](decisions.md#d-425)).

   Then add the release to `data/reference/boot-files.json` on `dev` before `stable` moves (step 6), in a pull request of its own that changes nothing outside `data/reference/`, because step 8 takes its commit
   to `main` and must not take the raised number along: a verifier that does not know a PC's release gives `not_met` (K-10). Read each image by its digest in `release/tested-images.json`, never by a tag,
   and record that digest as published:

   ```
   python3 -I tools/bootfiles.py add --image tgos --release VERSION --base DESKTOP_BASE \
     --registry ghcr.io/OWNER/tgos@sha256:... --published ghcr.io/OWNER/tgos@sha256:...
   python3 -I tools/bootfiles.py add --image tgos-nvidia --release VERSION --base NVIDIA_BASE \
     --registry ghcr.io/OWNER/tgos-nvidia@sha256:... --published ghcr.io/OWNER/tgos-nvidia@sha256:...
   python3 -I tools/bootfiles.py verify
   ```

   `--registry` also reads the layers TGOS's own build added (E-257), so it gives the image's own kernel and initramfs even
   where TGOS's build replaced the base's. Until 2026-12-16 this step came after `stable` had moved.

   Since [D-115](decisions.md#d-115), also list each image's deployment for K-11 ([D-121](decisions.md#d-121)):
   `data/reference/deployments.json` is inside the image, so a release cannot name its own deployment there. The release
   run reads the deployments on its lab VMs with `lab/record-deployments.sh`, which runs a copy of `tools/deployments.py`
   there as `sudo python3 -I deployments.py read` (its `read` needs only Python's standard library; E-284): each
   deployment's image, version and build id, the SHA-256 of its `.ostree.cfs` (`cfs_sha256`), and which one is booted.
   `lab/release-all.sh`'s step 2 (`lab/release-test.sh`, `tgos-dev`) reads after the update to the desktop image and, in the
   `nvidia` stage, after the switch to the NVIDIA image, before that stage reverts the VM; step 4 (`lab/image-install-test.sh`,
   `tgos-iso`) reads the fresh installation of the desktop image (the ISO holds only that one). `lab/release_judge.py
   deployments` then judges the three reads into `evidence/M5/VERSION/deployments.txt`, and the run stops unless each shows
   one booted deployment of the release, built with the build id `release`, and the installation's digest equals the
   updated VM's. That an installation from the ISO gives the same digest as an update was seen once, for a dev build (D-115's
   question 2, E-231 step 9, VIRTUAL): should they differ, the run stops, and listing both needs a decision
   first. Then, on `dev`, with HEX the digest that `deployments.txt` names for each image (for `tgos`, the value both
   VMs showed):

   ```
   python3 -I tools/deployments.py add --image tgos --release VERSION --cfs-sha256 HEX
   python3 -I tools/deployments.py add --image tgos-nvidia --release VERSION --cfs-sha256 HEX
   python3 -I tools/deployments.py verify
   ```

   With a VM's disk mounted on the lab host, `add --sysroot MOUNTED_ROOT` reads the digest itself and refuses a build whose
   build id is not `release`, another image or another version (E-259). A fresh `bootc install-to-filesystem` (never
   started) and an update to the same lab build gave the same `.ostree.cfs` (E-231 step 6, VIRTUAL); an ISO install gave
   the same `.ostree.cfs` as an update, without fs-verity until `tgos-verity-migrate` ran on its first start (E-231 step 9,
   VIRTUAL, one run). `lab/record-deployments.sh` and `tools/deployments.py read` ran in two lab VMs of a dev build
   (E-231 steps 8b and 9, VIRTUAL). First done for 0.1.9: its release run recorded and judged the reads, 5 of 5, and the installation
   and the update had the same digest (E-286, VIRTUAL).
5. Try the version on one PC: `sudo bootc switch --enforce-container-sigpolicy ghcr.io/OWNER/tgos:VERSION`
   **[UNTESTED]**: no run of this step is on record.
   Since [D-140](decisions.md#d-140) this PC is the development PC, and `stable` moves only after `tgos attest` there gave K-10's pass
   and `met` on a counted protected start of the version. Only the maintainer restarts it. On a PC with added packages `bootc switch`
   drops them (E-203); D-140 gives the `rpm-ostree rebase` there (done for 0.1.9, with the new kernel parameters added by hand:
   [record](../evidence/M5/0.1.9/real-pc/README.md); for 0.1.10 none were new, [record](../evidence/M5/0.1.10/real-pc/README.md)) and back.
   **For the first version with the new keys:** its [way back](update-keys.md#before-the-first-version-with-the-new-keys-goes-to-all-pcs-its-way-back) is made and has passed its release run before step 6 ([D-362](decisions.md#d-362)). No other version needs that.

   Install from the installer for people once in a VM too, before anybody gets it ([D-100](decisions.md#d-100)): the release run installed only its unattended twin. By hand, or on one of GitHub's machines within two weeks of the release run, with a line
   `NAME installs-VERSION-of-run-ID two-equal-disks a-nearly-full-efi-partition` in [request.txt](#the-lab-on-githubs-machines) (automated input; done so for 0.1.10, [outputs](../evidence/M4/0.1.10/cases/README.md)).
6. "Run workflow" by hand with `version` set to the version and `back_from` empty, on the version's tag (the job reads that commit's
   `release/tested-images.json`). For 0.1.7, run 48602246947 moved `stable` of both images at 17:23 UTC; for 0.1.9, run 51180893573
   at 22:05 UTC; for 0.1.10, run 51459879746 at 23:10 UTC.
7. In the lab, what a PC gets from GitHub now (VIRTUAL, with GitHub's real registry and keys; both need `stable` to give the
   tested images):

   ```
   bash lab/github-update-test.sh OLD-UNATTENDED-ISO --by-itself
   bash lab/github-nvidia-test.sh
   ```

   Or on one of GitHub's machines, which needs nobody's PC and no ISO: "Lab cases" (`lab.yml`), "Run workflow" on `main` once it has
   the released version (step 8), never on `dev`, whose verifier can ask for more than the released version gives (E-499), with `cases` set to `published-0.1.9` (the previous version; [The lab on GitHub's
   machines](#the-lab-on-githubs-machines)). For 0.1.9 and 0.1.10 both passed there, 33 and 17 checks in about 50 minutes (E-495, E-499). Copy the output
   from the job's log into `evidence/M5/VERSION/`.

   OLD-UNATTENDED-ISO is the previous version's `…-LAB-unattended.iso`; `--by-itself` is for a previous version that already
   follows the published address (0.1.6 and later). For 0.1.7 both passed, 33 and 17 checks, from 17:23 UTC on (E-059 c and d).
8. Bring `main` to the released commit: merge the tag into a branch from `main`, take the commit with the lists of step 4 from `dev` (`git cherry-pick`; the tag cannot have them, because no version lists its own deployment). `git diff vVERSION -- src image packaging` then
   shows nothing: otherwise the commit held the number of the next version too, and `main` would name a version that does not exist. Open a pull request (0.1.9: #266). Never move `main` to `dev` when `dev` already holds work for a later version.
9. **On the same day as step 6,** publish the page of the release: `release/notes-VERSION.md` as its text, the installer that was tried in step 5, in parts of less than 2 GiB (`split -n 4`, named `ISO.part1` to `ISO.part4`)
   and `SHA256SUMS` with a line for the whole file and one for each part ([D-100](decisions.md#d-100)). From version 0.9 on installed PCs read this page. When `stable` does not give what it names, their page Updates says a day later that the update does not come, and after two weeks a notice at the login
   says it too ([D-396](decisions.md#d-396)). Then let GitHub check the parts
   and sign what they give together: `gh workflow run iso.yml --ref main -f tag=vVERSION`.
10. Name the version where people look for it, in one pull request into `main`:

    - [README.md](../README.md): each link to the page of the release (the link "Download" at the top, the step "Download TGOS", and one in a warning, if there is one), the note at the top that says on which PCs the version has run, and
      under "Is my PC ready?" the boards on which it does not start.
    - [The guide](install-and-recovery.md): the box "How this guide was tested", the sentence "The installer ISO of VERSION has been public since" with its day, the boards at the start of section 1, and the step "Download, join and check the
      file" in section 2: the names of the files, the size, the SHA-256 and the day on which GitHub signed it.
    - [The help page](when-something-goes-wrong.md): the line "The page is for version VERSION.", and the boards in "The PC does not reach the desktop after an update".
    - [docs/overview.md](overview.md) ("The current version is") and [docs/status.md](status.md#versions).

    The boards, and what was seen on a real PC, are facts about one version. So read each line that still names the version before, here for 0.1.10. "Up to 0.1.10" stays; what is said about the version that people download now has to be true of the new one:

    ```
    grep -nF 0.1.10 README.md docs/install-and-recovery.md docs/when-something-goes-wrong.md docs/overview.md
    ```

    The pull request runs the lines of the guide's step on Windows, Linux and macOS. On its branch, and on `main` after the merge, this has to end with "everything names it"; "its release is not finished" means that the pages still name the version before:

    ```
    python3 -I tools/newest-version.py --finished
    ```

    Then merge `main` into `dev`. Without `--finished`, as the unit tests ask (`tests/test_newest_version.py`), the pages may name the version before as long as all of them do. So a page that was left out fails the tests of every pull request, but
    a step 10 that was left out as a whole does so only when the next version is in `release/`.

An installed PC looks at `stable` once a day. **To take a bad version back, publish the older content as a new version with a
higher number, and put the word "withdrawn" into the name of the bad version's release** ("TGOS X.Y.Z (withdrawn)"; [what else to change](#a-withdrawn-version)). From version 0.9 on, installed PCs read the names of the releases: one that `stable` does not give, and that is out for more than a day,
is told to the person as an update that does not come ([D-396](decisions.md#d-396)). For the same reason `stable` moves on the day on which the release is published. From the version after 0.1.10 on, a PC does not take a version with a lower number by itself
([D-304](decisions.md#d-304)). A run by hand with an older version still helps at once: it keeps the bad version from the PCs that do
not have it yet. Give it the version that comes back in the field `version`, and the bad one, which `stable` gives at that moment, in the field `back_from`. When the two editions differ, because a move stopped between them, name the later one. Without the second field no run moves `stable` to a lower
number, and "Re-run" on an old run moves nothing either: it only finishes a move that stopped between the two editions ([D-488](decisions.md#d-488)). Start it on `dev` or on the newer version's tag: the list in the older tag does not know the newer version, and the run stops. Until `main` has these rules, with version 0.9, a run on `main` or on the tag `v0.1.10` goes back without asking ([KI-581](known-issues.md)). It also takes PCs with 0.1.10 or an earlier version back, except two kinds of
PC that the workflow's header and [install-and-recovery.md §6](install-and-recovery.md#6-updates) name. On GitHub this has
never been done **[UNTESTED]**; it was shown with the real programs against a test registry (E-055,
[record](../evidence/fixes/updates/taken-back/README.md)). A version with new keys refuses the versions before it, also by hand. What to do on such a day is in [update-keys.md](update-keys.md#before-the-first-version-with-the-new-keys-goes-to-all-pcs-its-way-back).

What "older" means for a PC with local rpm-ostree changes (KI-09): rpm-ostree compares the time stamps of the two images, and an
image's time stamp is its Bazzite base's creation time, because `lab/image-build.sh` builds with the base's `SOURCE_DATE_EPOCH`;
`TGOS_RELEASED` sets only the label `org.opencontainers.image.created`. 0.1.7's stamp is 2026-11-25 (base 45.20261125), 0.1.8's is
2026-12-07 (base 45.20261207). A layered 0.1.7 took 0.1.8, and refused 0.1.7 again when the lab's `stable` went back ("chronologically
older ... use --allow-downgrade"; E-145, VIRTUAL). So a version that is to take such PCs back from a bad one must be built on the same
base as the bad version or a newer one; a rebuild of an older version's content on its own older base is refused just like that
version. When the base itself is what is bad, the take-back goes back to the older base with a date floor ([D-088](decisions.md#d-088),
E-176): set `IMAGE_DATE_FLOOR` in `lab/bases.sh` to the later of the bad version's two image dates, because its desktop and NVIDIA images
are dated seconds apart (0.1.8: `2026-12-07T04:43:55Z` and `2026-12-07T04:44:02Z`). Read both with
`skopeo inspect docker://ghcr.io/OWNER/tgos:VERSION | jq -r .Created` and the same for `tgos-nvidia`. `lab/image-build.sh` then gives both
images that date where it is later than the base's. Leave it in `lab/bases.sh` until a base newer than it comes; a later version on the
older base would otherwise be refused in the same way. Empty, the build is unchanged: GitHub built the same digests with and without the
change (E-176). That a PC with local changes takes such an image was seen in a VM on 2026-12-15 (E-200, VIRTUAL, [record](../evidence/M5/0.1.8/layered-update-0.1.7-floor/README.md)): the VM took it by
its daily update without `--allow-downgrade` and kept its package, after the lab had cleared uupd's failed state from the refused runs
(`systemctl reset-failed`). Not shown: the NVIDIA image, a release through GitHub, a PC. The lab's tools for it: `lab/takeback-image.sh v0.1.7 2026-12-07T04:44:02Z` builds 0.1.7's code on its own base with that floor and pushes it to the lab
registry as `tgos:0.1.7-floor`, and `lab/layered-update-test.sh 0.1.8 cowsay 0.1.7-floor` then moves `stable` to it after the refused step. That works for versions up to 0.1.10: such a rebuild keeps the old number, and a later version removes it (D-304). A real take-back has a number of its own.
The run that moves `stable` prints both images' dates and, when the new version is dated
before the one `stable` holds, shows a warning for each image that names KI-09 and the floor. It also warns when the new version has a lower
number than one that came after 0.1.10, because the PCs that run that one keep it (D-304). It moves `stable` all the same, because that keeps the bad version from the other PCs (`.github/scripts/stable-in-container.sh`; E-149, UNIT, and the dates of 0.1.7 and 0.1.8 read from ghcr.io).

#### A withdrawn version

**[UNTESTED]**: no version was withdrawn yet. So that nobody downloads the installer of a bad version either, on the same day and in one pull request into `main`:

1. `release/notes-X.Y.Z.md` begins with a paragraph that starts with `**Withdrawn.**` and says why, and which version to take. The page of the release gets the same text.
2. The places of step 10 name the version before again. `python3 -I tools/newest-version.py --finished` wants that from this paragraph on, and has to end with "everything names it".

Then merge `main` into `dev`. The version that takes the place of the bad one starts from `main`, with the bad change taken out (`git revert`), and goes through the ten steps. The whole older version cannot be put back there: tried with 0.1.10's code, `main`'s
lists and tests did not fit it, and the unit tests failed before the release run (UNIT). Not from the older version's tag: its `release/tested-images.json` does not know the bad
version, so its run would not move `stable` (D-488), and its pages name a version that is older still.
Only the way back from the first version with the new keys is made from the older tag, before it is needed: [its steps](update-keys.md#before-the-first-version-with-the-new-keys-goes-to-all-pcs-its-way-back) take the list and what else is missing there along.

The release run always makes an installer. When a version is to have none for people, its notes say so in a paragraph that starts with `**No installer.**`. The pages then go on naming the version before, and step 10 wants only its deployments.

### Changing the base

`python3 -I tools/base-news.py` says in a few seconds whether there is a newer base, and with which kernel. With `--records` and a clone of the kernel project's CVE records (about 700 MB) it also counts the published flaws that this kernel repairs (E-549, [record](../evidence/fixes/base-news/README.md)).
For the version after 0.1.10 it also names the newest Linux of the same series, and `.github/workflows/base-news.yml` runs it each morning and keeps an issue open while there is a newer base ([D-342](decisions.md#d-342)). Each further base gets a comment there (E-970), because GitHub sends a message for a new issue or comment and none for a changed text. GitHub starts that run from `main` only, and it looks at the bases of `dev`.
In the same way `python3 -I tools/launcher-news.py` fetches today's Steam and Epic Games Launcher (about 260 MB, ten seconds on a fast line) and says whether they still write the lines that `tgos why` reads. `.github/workflows/launcher-news.yml` runs it each Friday
and keeps an issue open while something is missing ([D-407](decisions.md#d-407)). When it does, change the reader in `src/tgos/gamelogs.py` first and then the sentences in the tool, with a test for the old and the new form: players have both for a while.

**In one step** (E-663, [record](../evidence/fixes/kernel-in-time/README.md)):

```
git clone --depth 1 https://git.kernel.org/pub/scm/linux/security/vulns.git RECORDS
python3 -I tools/new-base.py NEXT_VERSION --records RECORDS
```

It changes `lab/bases.sh`, the kernel's name beside the list of boot files when the kernel is new, the list of modules, two of the new kernel's three tables and the list of missing repairs (K-15), in about ten minutes, and refuses a base that is older or whose two editions do not match. It takes any tag of Bazzite's with `--tag`, also a dated one
such as `testing-45.20261229`, which gives both editions of one day even when only one of them has a newer build since. Then it prints the lines for `lab/github/request.txt` that
compare the bases and sweep the new kernel, and what a person has to read.

The packages of the everyday programs are the one part that needs podman and root (D-530): the build stops, and `tests/test_look_apps.py` fails, until their list fits the new base.

```
. lab/bases.sh; podman run --rm -v "$PWD/packaging/apps:/apps:z" "$DESKTOP_BASE" bash /apps/choose.sh
```

What each part is for, and how to do one alone:

The two Bazzite bases stand only in `lab/bases.sh`. TGOS boots each base's kernel unchanged. It booted the base's initramfs
too until D-115; since 0.1.9 it builds its own (`image/build/build-initramfs.sh`). Since 0.1.9 every image lists what it boots
in `data/reference/boot-files.json` (K-10, [D-106](decisions.md#d-106)). The image build stops when
the image's own kernel or initramfs is not listed for its variant (`image/build/build.sh`, section 8b, report
`/usr/share/tgos/build/boot-files.txt`). So a base change and the name of a kernel that is new land in the same commit:

```
python3 -I tools/bootfiles.py add --only-a-new-kernel --image tgos --release NEXT_VERSION --base NEW_DESKTOP_BASE --registry NEW_DESKTOP_BASE
python3 -I tools/bootfiles.py add --only-a-new-kernel --image tgos-nvidia --release NEXT_VERSION --base NEW_NVIDIA_BASE --registry NEW_NVIDIA_BASE
python3 -I tools/bootfiles.py verify
```

With `--only-a-new-kernel` the command adds nothing when the list holds the base's kernel for that image already: the initramfs that Bazzite made is no file of TGOS, and an entry for it
would let K-10 take a start of the plain base for a version of TGOS ([D-571](decisions.md#d-571)). A kernel that an entry of the list withdraws is refused. A kernel that is new gets no entry either: the command names it, with its version, its file's two digests and the base, in `data/reference/base-kernels.json` next to the list
([D-572](decisions.md#d-572)). The image build reads that file to name its own initramfs for the kernel; no check of a PC or of a verifier reads it. Each edition has at most one name there, the kernel of its pinned base, and the name goes
when the list gets a version of TGOS with that kernel. `verify` reads both files. By hand a name is only ever taken out. A fault in the name of one edition stops the step for the other one too: run the step for the edition that the message names first, or delete the file and run it for both.

Each `NEW_..._BASE` is the pinned reference from `lab/bases.sh` (`ghcr.io/ublue-os/bazzite@sha256:...`). `--registry` streams
only the kernel and initramfs layers, and for a TGOS image also the layers TGOS's own build added (E-257, [record](../evidence/fixes/registry-own-layers/README.md));
Bazzite's layers are zstd, so the `zstd` command must be installed. It checks every digest; `--root DIR` reads a mounted image instead (`podman image mount`). `add` also reads from the
initramfs whether it writes the security state into the TPM's record (`records_state`, [D-331](decisions.md#d-331)). Both also read the kernel's
`usr/lib/modules/<version>/config`: `add` refuses a kernel built with an initramfs, kernel parameters or a boot
configuration of its own, because K-10's D-125 rule does not hold for it, and the image build stops on such a kernel too
(E-254, [record](../evidence/fixes/ki150/README.md#the-build-gate-e-254)). The file is taken only when it is the config the
kernel carries inside, which they unpack from `vmlinuz` with Python's zstd module (3.14, or `backports.zstd`) or else the
`zstd` command (E-371, [D-132](decisions.md#d-132)). The values of the 0.1.8 bases equal those of the
published 0.1.8 images (E-211, [record](../evidence/fixes/boot-files/README.md)). When a version is published, add its
release name and the published digests to the entries it uses (`add --published ghcr.io/OWNER/tgos@sha256:...`, the same
command with the image's own reference; [Publishing a version](#publishing-a-version) step 4); `tests/test_boot_files.py` checks that every version in
`release/tested-images.json` is listed for both images. A verifier must have the list of a PC's release: an older one
gives `not_met`.

A new kernel must also be examined before its version can be released, because K-6's completeness tests read three tables
of each kernel: `tests/fixtures/kernel/early-words-<kver>.tsv` (the words it looks up outside its parameter tables),
`initcalls-<kver>.tsv` and `param-effects-<kver>.tsv` (every word that changed a protection when the kernel was booted with
it). `tests/test_examined_kernels.py` fails when an entry names a version in `release/tested-images.json`, or names no
version, and its kernel lacks one of them, or when their headers name another kernel ([D-127](decisions.md#d-127)). The
first two are read from the kernel's files without booting it (`evidence/fixes/real-pc/kernel/tables.py early` and
`initcalls`); the third is a lab sweep that boots the kernel once per word (`param_sweep.py`, judged with the real policy by
`report.py`, VIRTUAL). How the 7.3.6 tables were made: [record](../evidence/fixes/real-pc/kernel/README.md). An entry that
names only versions not yet tested may wait for them, so a base change can land on `dev` first.

Since D-115 the list, or `base-kernels.json`, names the kernel that TGOS boots; the initramfs that TGOS builds on it is added from a lab
build before the release run ([Publishing a version](#publishing-a-version)). Until then every TGOS build adds its own
initramfs to the image's copy of the list, under the name `image build VERSION`, and only for a kernel that the list
holds for the image or that `base-kernels.json` names for it (D-572). `tests/test_boot_files.py` checks that one of the two has the kernel of both pinned bases.

Before the base is taken, compare the two: a line `NAME compare-bases VERSION` in `lab/github/request.txt` on a `wip/` branch does it on
GitHub's machines ([the lab there](#the-lab-on-githubs-machines)), and `lab/compare-bases/compare.sh` holds the steps. It ends with an error when something would stop the
build. These of its findings need a person, because the build passes with them (E-500):

- "only old: extra/..." or "hardware ids gone": a driver dropped out of the base. Say so in the notes, and look why ([KI-277](known-issues.md)).
- "RECORD IS BEHIND": bootupd's record names another boot loader than the base has. The build corrects it ([D-230](decisions.md#d-230)).
- A new program under "programs that run with more rights than the person who starts them": the build stops until somebody has read it and put it on the list in `image/build/root-programs.py` ([D-231](decisions.md#d-231)).
- The change logs of the kernel between the two versions, for faults that came as well as for those that went ([KI-276](known-issues.md)). Bazzite's kernel is not the kernel project's:
  a change that is missing in the change log may be in Bazzite's kernel all the same ([KI-191](known-issues.md)).
- "missing in amdgpu.ko" and the like, at the end of `kernel.txt`: the new kernel says something in other words than `tgos why` knows (`tools/kernel-words.py`, E-815). Nothing breaks, but that cause would no longer be named.
  Look in the new kernel's source for the new words, and teach the reader both.
- `flaws.txt`, the published flaws of both kernels by the kernel project's CVE records: how many the new kernel repairs, which it still has, which came with it, and in which part of the kernel each one sits
  (E-541). Begin with the group "programs", and with parts that a program without root can make the kernel load. A module that few people need can be closed ([D-221](decisions.md#d-221)).

`awaited.txt` says whether a new base brings a repair that TGOS waits for, so that nobody has to remember to look (KI-782, D-626). Such a repair can only come with a base, because TGOS takes the base's kernel and
graphics drivers unchanged, and a PC may carry a workaround until it comes. `tools/awaited-repairs.py` has the list, `AWAITED`, and for each repair its marks: names that only the repair brings, of a function in a
kernel module or of an option in a library. Each answer is a line that begins with it. NOT THERE: nothing to do. ARRIVED: every part is in the base. PARTLY: one part came without the other, which repairs nothing
for a game. LOOK AGAIN: no mark, but the kernel is of a newer series than the last one whose source was read, and the repair may have other names there. COULD NOT BE FOUND OUT: a file is not where the tool looks,
or is there twice, so look at the base by hand. For the one repair on the list, [its record](../evidence/fixes/amdgpu-sparse-rebinds/README.md#when-a-base-brings-the-repair) says what to do after each answer.
By hand, on the pinned base: `python3 -I tools/unpack-base.py FOLDER`, then `python3 -I tools/awaited-repairs.py --root FOLDER`. The tool knows only its marks: it misses a repair under other names, and a mark does
not show that a repair works. A new entry is one more `Repair` in `AWAITED`, as the comment there says, and a made-up base for each answer in `tests/test_awaited_repairs.py`. What the tool said about both bases of
0.1.10, about the desktop base that `dev` is built on and about real compiled files is [kept](../evidence/fixes/amdgpu-sparse-rebinds/awaited/). **[UNTESTED]**: the comparison's section `awaited` has not run on one of GitHub's machines. The unit tests run it on made-up folders, with a stand-in for podman.

The build also stops when a kernel guard does not fit the new kernel, when the kernel no longer has Yama's list or a parameter of Protected Gaming Mode (`image/build/kernel-check.py`, [KI-558](known-issues.md)), and when systemd's logind or KDE's lock screen no longer has a name that
`tgos-screen-open` reads ([KI-559](known-issues.md)). `kernel-check.py` writes into the build's log what it saw of each parameter:

- The names of `lockdown`, `module.sig_enforce`, `intel_iommu`, `amd_iommu`, `iommu.passthrough`, `iommu.strict`, `efi`, `lsm`, `proc_mem.force_override`, `ima_policy` and `module_blacklist`, as the kernel registers them.
- The words `integrity`, `on` (of `intel_iommu`), `force_isolation`, `ptrace` and `critical_data`, where the code behind the parameter names them. A kernel that is compiled in another way can stop the build here although the word still works: read that function first.
- `disable_early_pci_dma` only as a text in the kernel's file. `no_disable_early_pci_dma` is enough for that.
- Of the six settings `sysctl.*` only the last part of the name (`ptrace_scope`), not the folder.
- Not looked for: values that are numbers, the list of `lsm=`, the module of `module_blacklist=`, and `systemd.import_credentials=no`, which systemd reads.

Whether the new kernel takes the guards, and whether a locked PC is still seen as locked, shows in a VM: before the new base is on `dev`, run the cases `kernel-parts-that-no-game-needs`, `memory-of-games` and `a-usb-device-waits-until-the-pc-is-unlocked` with its image
(`NAME on-this-build CASE...`, [the lab there](#the-lab-on-githubs-machines)). These cases do not show what a parameter does. `lab/image-validate.sh` prints the running system's `lockdown`, `module.sig_enforce`, `ptrace_scope`,
`kptr_restrict` and the types of the IOMMU groups.

The same for any unpacked base, and for a question between two releases, such as how much a waiting kernel update would repair, without a comparison:

```
git clone --depth 1 https://git.kernel.org/pub/scm/linux/security/vulns.git RECORDS
python3 -I tools/kernel-flaws.py --records RECORDS --base ROOT --closed image/files/usr/lib/modprobe.d --other 7.3.10
```

It finds the parts by the kernel's own build files, which Bazzite's image holds in `/usr/src/kernels`. It goes by the version's number, so a fix that Fedora or Bazzite took in early still counts as open, and a flaw without a CVE is not there at all.

After the first build on the new base, look for `NOTE` in the build's lines (`image-build.txt` of the lab, the last step of the build on GitHub). `own-name: NOTE` names each text about the system that the new base words
otherwise, and each new one that says Bazzite ([D-420](decisions.md#d-420)): change it in `EDITS` of `image/build/own-name.py`, or put it on `KEEP` with the reason. `quiet-start: NOTE` names a repair of the start's log that no longer fits.
`packaging/xwayland: NOTE` says that the new base has a repaired Xwayland itself: then TGOS's own copy can go ([packaging/xwayland](../packaging/xwayland/README.md), [D-585](decisions.md#d-585)).
`packaging/kwin: NOTE` says that the new base's KWin has the first half of our color repair itself, so our patches no longer fit and its own KWin stays: read there whether it has the rest, or games may stutter with HDR again.
A base with another KWin that lacks it stops the build ([packaging/kwin](../packaging/kwin/README.md#when-the-base-has-another-kwin)).

When the driver for Fanatec wheels comes back, `udev-check.py` will stop at two lines of `71-fanatec.rules`: read them, then add them to its list.

`data/reference/kernel-fixes.json` says which published repairs each kernel lacks (K-15, [D-340](decisions.md#d-340)). `python3 -I tools/kernel-fixes.py --records RECORDS` writes it again in five seconds. Run it with a new base, before a release run, and before a verifier is updated: with a list older than eight days K-15
does not pass anymore. The records must not be newer than kernel.org's pages; the program stops then.

To refuse a released kernel (a vulnerable one, threat-model R10), set `withdrawn` of its entries to the reason by hand,
run `tools/bootfiles.py verify`, and publish a version and a verifier with the changed list. One entry with a reason refuses the kernel in every release
that has it. Since version 0.9 a withdrawal that cannot be read refuses too ([D-466](decisions.md#d-466)): the kernel that the entry names, or every kernel when no name can be told.
A kernel that only developer builds have had has no entry, and needs none to be refused: a build with a kernel that neither the list nor `base-kernels.json` names stops, so take its name out of `base-kernels.json`, or pin another base. A remote
verifier never knew such a build. A PC that has it installed keeps that build's own entry, so its own check goes on passing until it gets another version (D-572).
An older version reads this file too, when a PC goes back to it. So **never change the format's name in it, and never add a key with `withdr` or `refus` in its name**: the older version would refuse its own start. Another format needs another file name.
In `grub-allowlist.json` only `refusal` may have `refus` in its name: a verifier does not start with a list that has another such key.
`verify` and the image build stop on such a list.

### A version that only brings a newer kernel

For a published flaw with which a program without root can become root or change protections, or when the next version is more than two weeks away ([D-342](decisions.md#d-342)). It is the last published version with a new base, so its tests can be few. What else came to `main` after the tag goes into the image too, such as the list of games: read `git diff vLAST origin/main -- image src packaging data` before the run. **[UNTESTED]**: no version was made this way yet.

1. A branch `wip/kernel-VERSION` from `main`, once the last version is through [step 10](#publishing-a-version): that is its tag, with what came to `main` after it. On a branch from the bare tag these still speak of the version before, and the unit tests fail when the new version comes
   into `release/`. At 0.1.10 `main` does not have the next step yet; there take it from `dev`: `git checkout origin/dev -- tools/new-base.py tools/base-news.py tools/kernel-flaws.py tools/unpack-base.py tools/bootfiles.py tools/kernel-fixes.py src/tgos/policy/bootfiles.py image/build/build.sh tests/test_boot_files.py tests/test_kernel_fixes.py`
   (since D-572 the step names a new kernel in a file that 0.1.10's build does not read; `build.sh` has to be taken by its section 8b, not whole). Two tests of
   that last file fit only `dev`'s code, `test_the_genuine_protected_boot_of_the_0_1_7_base_passes` and `test_any_start_without_the_mark_leaves_k10_unknown`: take them as `main`'s file has them, the second one's name there is
   `test_control_any_distribution_without_the_protected_mode_is_judged_without_k10`; then all 61 pass. Older versions lack more (the comparison and the release run on GitHub's machines) and are no start for this.
2. `python3 -I tools/new-base.py VERSION`, and the version raised ([above](#the-image-and-the-isos)).
3. The two bases compared and the kernel swept on GitHub's machines (the lines that the step prints; about 35 minutes with four machines). Every finding is read, and the kernel's change log. A finding that needs more than a line in a list means a version of the usual kind.
4. The unit tests, and TGOS's own initramfs in the list ([Publishing a version](#publishing-a-version)).
5. The release run (two and a half to three and a half hours [on GitHub's machines](#the-release-run-on-githubs-machines)), and beside it the VM cases that a kernel, or the systemd and KDE that come with it, can break: `kernel-parts-that-no-game-needs`, `memory-of-games`, `androids-driver-and-programs`, `networks-that-people-use` and `a-usb-device-waits-until-the-pc-is-unlocked`, where the version has them.
6. Published and tried on one PC before `stable` moves, as every version ([D-140](decisions.md#d-140)). `dev` keeps its number when it gets the tag: it is higher.

The change of the base goes to `dev` as well, in a pull request of its own, unless `dev` has it already.

### Developer builds

A developer build is a pre-release: it has the number of the version it leads up to, and calls itself "TGOS X.Y.Z pre-release" in the boot menu and on the page Updates ([D-425](decisions.md#d-425)). So the number on `dev`
([where it stands](#the-image-and-the-isos)) is raised as soon as a version has its tag ([Publishing a version](#publishing-a-version), step 4). A pre-release gets no page among GitHub's releases: installed PCs would tell their owners of an update that does not come ([D-396](decisions.md#d-396)).
The first build with a new number goes through a VM before the development PC gets it: the lines `NAME developer-VERSION` and `NAME developer-VERSION PACKAGE` in [request.txt](#the-lab-on-githubs-machines), with the last tested version, take about an hour.
On that PC `python3 -I tools/load-dev-build.py` loads it: the PC has added packages, which `ujust tgos-updates dev` would drop. The program pins the running version, so that it stays in the boot menu, adds the new version's kernel parameters (KI-08), takes the
build back when a check fails, and never restarts the PC. With `--look` it only looks. While a developer build runs, it loads the next one if a tested version is pinned, which stays the way back.
With `--digest sha256:... --hold` the PC follows that one build, and the daily update brings no newer one; without the two options the program loads the newest build and ends that. A PC that follows `tgos-dev:latest` already gets the newer builds by the daily update, and the program loads only a held one there.

Every push to `dev` builds both images and publishes them at once, signed and untested, as `tgos-dev:latest` and
`tgos-nvidia-dev:latest` (also `:gCOMMIT`). That takes about 45 minutes of GitHub's machines (DEVELOPMENT.md section 5a; the
first good run was 48484399802 for 6a2dccd). Only a PC whose owner chose them follows them (`ujust tgos-updates dev`). A
signature names its repository, so no PC accepts a developer build under the names `tgos`
or `tgos-nvidia` ([data/update-source.json](../data/update-source.json)). Up to 0.1.10 they are signed with the same key as the tested versions, later with one of their own ([D-360](decisions.md#d-360)). GitHub
has both keys and signs each developer build with both, so that PCs with 0.1.6 to 0.1.10 can take it too ([D-363](decisions.md#d-363)). If the first key is missing or another one, the job stops before `latest` moves, until a tested version with the new keys is out;
after that it only warns.

## Physical validation

A real PC is tested by the protocol in [physical-validation.md](physical-validation.md), steps 0 to 8, on a dedicated test
machine. What the first PC has passed is in that document's introduction. On the test machine, in Protected Gaming Mode, the
attacks on the attestation that need no restart are one command, `sudo python3 -B lab/suite/physical.py --out DIR` (13 passed,
0 failed, in three minutes, on 2026-12-11; E-067). `--only N-08a` runs the test of the kernel, which leaves traces until the
next restart, so it belongs right before one. The tests that need a restart, as one command, are unfinished work on
`dev` (`lab/suite/physical_restarts.py`, [HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md)); E-070 is reserved for their first run on the real PC. The rules for the development PC (no restart except by the maintainer, the TPM's stored
state and Windows' partitions left alone) are in [CONTRIBUTING.md](../CONTRIBUTING.md), rule 5. `DIR/raw` holds the TPM's certificate and
stays private; only `DIR/summary.txt` and `DIR/summary.json` are made for publishing.

## Recording results

**Evidence.** Raw output goes under `evidence/`, in the layout of [evidence/README.md](../evidence/README.md). A text record
starts with comment lines that say what it is, where it ran (VIRTUAL or PHYSICAL), with which version and when, as
[quick-start.txt](../evidence/fixes/real-pc/lab/quick-start.txt) and
[update-by-timer.txt](../evidence/physical/first-start-2026-12-10/update-by-timer.txt) do. Some scripts write into fixed places
and replace what is there: `lab/image-build.sh` and `lab/image-iso.sh` (`evidence/M4`, unless `--evidence DIR` or
`EVID=DIR`), `lab/image-inspect.sh` and `lab/image-offline-tests.sh` (always `evidence/M4`), `lab/image-validate.sh` (always
`evidence/M5`), `lab/image-install-test.sh` (`evidence/M5`, unless `EV=DIR`) and `lab/suite/run-suite.sh` (`evidence/M6`,
unless `--out DIR`). The files there now are records of 0.1.0, 0.1.1 and the Fedora prototype: give a trial a folder of its
own.

**The experiment's row.** Every experiment gets a row in [DEVELOPMENT.md](../DEVELOPMENT.md) section 4, with the next number
of your block; E-070 is reserved. The columns are `ID`, `Date`, `Experiment`, `Result` and `Root cause / resolution`. As in the rows
E-064, E-065 and E-067 to E-069: the experiment begins with a bold title that says VIRTUAL or PHYSICAL, and links its record; the result
begins with a bold verdict (`**Works.**`, `**13 passed, 0 failed, in three minutes:**`); the last column says what failed and
why, and what was not shown. A choice between alternatives also gets a record in [decisions.md](decisions.md).

**Labels.** Each result says PHYSICAL or VIRTUAL and links its evidence. The levels, and how the older tags such as
**[VERIFIED, virtual]** map to them: [status.md](status.md#verification-levels). An instruction that nobody has run is marked
**[UNTESTED]**.

**Before a commit:**

1. Replace user names and the PC's network name in new evidence:

   ```
   python3 -I tools/redact.py evidence/NEW-FOLDER NETWORKNAME
   python3 -I tools/redact.py evidence/NEW-FOLDER NETWORKNAME --write
   ```

   The first only counts. The user names come from `--user NAME` (again for more), or else `$USER`, plus
   `~/.config/tgos/redact-names`, which stays outside the repository. They become `user`, the network name `lab-pc`, also in
   file names. Binary files, such as pictures, are reported and never changed. Its own description says that it is used on
   every new evidence folder before a commit; it came with 1a67945 (2026-12-10). It looks for these names and nothing else: step 2 finds
   serial numbers, disk ids, MAC addresses and more. Cut those by hand and say so in the file, as the notes at the
   end of [evidence/README.md](../evidence/README.md) record.

   It also looks **inside archives** (E-157, `tools/archive_privacy.py`): tar (plain, gzip, xz, bz2, and several tars one
   after another), zip (also behind a self-extracting stub), and single `.gz`, `.xz`, `.bz2` files, found by their contents and
   not by their names. It checks member names, link targets, tar owner names (`uname`, `gname`), pax headers, zip comments and
   extra fields, the header of every gzip member, and the content of every member, for the same names. One level of nesting
   is read; an archive inside that is reported as not read, as is a damaged inner archive (the scan goes on), anything over
   256 MiB decompressed or 100,000 members, a 7z, rar, cpio, ar, lz4, lzo or cab file, and a `.zst` file on a Python older
   than 3.14. It never rewrites an archive: a hit prints `ARCHIVE, not changed:` with the place, and the fix is to redact the
   files and make the archive again with `tar --owner=0 --group=0 --numeric-owner -c...` (or `--owner=user --group=user`). A
   names-only check misses what an archive's headers hold, which is how a local account name reached a pushed `.tar.xz` once.

   It also reads **UTF-16 text**, which Windows tools write (Windows PowerShell 5.1's `>`, `.reg` exports, event logs, UEFI
   variable names) and in which a zero byte stands between the letters: a file with a byte order mark whole, else every run
   of three or more printable ASCII characters. A name there, or in a binary file, prints `UTF-16 TEXT, not changed:` or
   `BINARY, not changed:`; cut it by hand or make the file again. Links are reported and never followed, other files that are
   not regular are not read, and printed paths have the names replaced. The run ends with exit status 1 when something was
   reported and not changed, 3 when something could not be read, 0 otherwise.
   `tests/test_archive_privacy.py` runs in the unit tests on every pull request and needs no private names: it reads every
   archive in the repository (a walk of the files, not `git ls-files`) and the UTF-16 strings of every file with zero bytes,
   and fails on a tar owner that is not `""`, `root` or `user` (a nameless id must be 0 or 1000), a home path of anyone but
   `user` (Windows' and macOS's own folders and placeholders such as `$USER` pass), an e-mail address (other than
   `example.*`, `.invalid` and a few project and vendor addresses), a MAC address, a disk id (`ata-`, `wwn-`, `nvme-`,
   `scsi-`, `usb-...-0:0`), a certificate, a private key or a PGP block, in a name, a header or a member (in a binary member,
   in its printable strings). Serial numbers in free text and the names of a TPM's keys are not looked for in archives. What else is not read: [record](../evidence/fixes/archive-privacy-2026-12-15/README.md#not-covered).
2. Search the commits for personal data, in the repository's folder and before the push ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 4):

   ```
   git log -p --format=fuller origin/dev.. | python3 -I tools/personal-data.py diff
   python3 -I tools/personal-data.py files evidence/NEW-FOLDER
   ```

   The first reads what each commit adds, its message, the addresses of who wrote it and who made it (`fuller` shows the second, which a `git cherry-pick` changes), and the names of its files. `git diff origin/dev...` in its place misses what one commit adds and a later one takes out or
   replaces: that is public with the branch all the same. The second reads whole files, before anything is committed. Both name the place, the kind and the text, and end with 1 when there is something:
   you decide what it is ([D-489](decisions.md#d-489)). They find:
   - a person's folder, an e-mail address, a Steam account, and the name of an account in a shell's prompt, in what `id` prints and in the journal's lines about logins and `sudo`;
   - the name of a PC, a machine-id, the UUID of a mainboard, a serial number, a disk's id (WWN, EUI, NQN and the names in `/dev/disk/by-id`);
   - a MAC address with colons, dashes or underscores, a public IPv4 or IPv6 address, the name of a Wi-Fi network;
   - a certificate (PEM, DER, base64 as `tgos attest` writes it, or hex), a private key and a recovery key of BitLocker.

   They do not find what has no form of its own, or one that much else has too:
   - a person's name, and what stands in a picture, a film or a PDF: they name them, so look at them. They say when a picture holds data of a camera, which can be the place where it was taken: take that out;
   - what stands in base64 other than a certificate, such as the event log and the IMA log of `tgos attest`: on a real PC they name its disks, network cards and files;
   - a serial number, the name of a network, a PC or an account, or a machine-id without the word for it, as in the tables of `lsblk`, `nmcli device wifi` and `ls -l`;
   - a serial number of letters only or of 28 and more hex digits, a MAC address with dots or without separators, and an IPv4 address of numbers below 100 without a word such as `inet`, a port or a prefix;
   - the UUID of a file system or a partition, and a TPM's keys;
   - in the file of a program: a name that is one plain word without quotes, because `hostname: str` is no PC;
   - the changes of a merge commit, unless `git log` gets `--cc`; in an archive, the kinds that step 1 does not name.

   The address of an author is public with each commit, and cannot be changed any more once the commit is on `dev`. Before that, give git the address that GitHub has for this (`git config user.email`, it ends with
   `@users.noreply.github.com`), and the last commit gets it with `git commit --amend --reset-author`. An address that is meant to be public can stand among the exceptions.

   The exceptions, `tools/personal-data-known.txt`, are what is made up, public or from a lab VM. Add a line there only for such a value; a name that somebody can really have counts only in the folder behind it.
   `tests/test_personal_data.py` reads every file of the repository in each run of the unit tests, except for machine-ids: one of a lab VM looks like the one of a PC. It also names each exception that nothing needs anymore. Then run the link check on the changed documents, and the unit tests if code or data changed.
3. When a fact about the current state changes, update [status.md](status.md) and search the other documents for the old
   wording ([CONTRIBUTING.md](../CONTRIBUTING.md), "Record it").

## Branches

| Name | What it is | Rules |
|---|---|---|
| `main` | the default branch: the released version, its documents and evidence, the lab's tools | Cannot be deleted or rewritten (since 2026-12-11). Documents, evidence and lab tools come through pull requests; a new version of the image comes only after a release run and a tag |
| `dev` | the developer line: every change of the image lands here first, before its tests are done. Its builds are pre-releases of the next version ([D-425](decisions.md#d-425)) | Every push builds and publishes developer images ([above](#developer-builds)). Bring it up to `main` before the next push of work ([roadmap.md](roadmap.md)) |
| `next` | the developer line's other name while 0.1.7 was made: `main` was merged into it three times (`Merge branch 'main' into next`: 2e44512, f28a325, fe189a8), and 0.1.7's release ran from a worktree of it (E-057; the folder's name is in the first line of [its log](../evidence/M5/0.1.7/release-run.log)) | Unused since; no workflow or script reads it |
| `vX.Y.Z` | a released version: `v0.1.6` is fc33963, `v0.1.7` is b6a30b4, `v0.1.8` is 44c552c | Pushing one starts the signing. Never moved or deleted (since 2026-12-11) |
| `wip/...` | unfinished work, saved before a long run can stop | What each holds: [status.md](status.md#branches) |
| other names | the branches of pull requests | |

When `dev` is an ancestor of `main`, it moves up without a merge. When it is not (on 2026-12-22 each held commits that the
other lacked), `main` is merged into `dev` instead. The first push builds and publishes developer images; no workflow runs
for `next`:

```
git fetch origin
git push origin origin/main:refs/heads/dev
git push origin origin/main:refs/heads/next
```

**[UNTESTED]**. For 0.1.7 the order was: the image changes on the developer line, `main` merged into it when `main` had moved,
the release run, the tag, and then `main` moved forward to the developer line (`main`'s first-parent history runs through
2e44512, f28a325, fe189a8, 09bf0bb and b6a30b4).

## Commits and pull requests

As `git log` shows them:

- **Subject:** one plain sentence that says what changed or what was found, without a type prefix; a folder name with a colon
  in a few (`tools: ...`, `release/: ...`). The experiment's number in parentheses when there is one, for example
  `Attacks on the attestation tried with a real TPM: 13 passed, 0 failed (E-067)` (5b4cf87).
- **Body:** what was seen and why the change was made, in short plain paragraphs or lists, sometimes grouped by place
  (`In the image:`, `In the lab and on GitHub:` in adcc0e1).
- **Trailer:** every commit except the first and the merges ends with a `Co-Authored-By:` line for the AI assistant that
  wrote it.
- **Unfinished work:** `WIP, not finished: ...` on a `wip/` branch (35c2bb0, a158335). Merges of `main` into the developer
  line kept git's message (`Merge branch 'main' into next`).
- **Pull requests:** since 2026-12-11 changes reach `main` as pull requests from a branch of their own, merged with a merge
  commit (not squashed) whose subject is the pull request's title and its number: `(#1)` 9fbe38f, `(#2)` 674fb5c, `(#3)`
  5c9b454. GitHub runs the unit tests for a pull request (`tests.yml`), and nothing else; run the checks above before.
