# TGOS PCs on a machine without KVM

These tools run TGOS on a cloud machine: root, 4 cores, 16 GB of memory, 60 GB of disk, no `/dev/kvm`. They were written for the update and recovery
cases of [release-criteria-0.9.md](../../docs/release-criteria-0.9.md). There are two kinds of PC:

| | the whole PC | the soft PC |
|---|---|---|
| What runs | everything: firmware, Secure Boot, GRUB, the kernel, the desktop, in QEMU's software emulation (`LAB_ACCEL=tcg`) | the installed system's real programs on a real disk image, with this machine's kernel ([pc.py](pc.py) says what is not real) |
| A start | 6 to 10 minutes | 5 seconds |
| An update | about half an hour | about 2 minutes |
| Level | VIRTUAL | UNIT |
| For | the boot menu, the firmware, keys, the TPM, SELinux, the desktop | many power losses, full disks, lost networks and broken updates in every order |

Both start from a disk that `install-disk.sh` makes with the image's own `bootc install to-filesystem`, and both take their updates from
`registry.py`, which answers as `ghcr.io` on this machine only.

| File | Arguments | What it does |
|---|---|---|
| `images.py` | `STORE pull NAME REPO:TAG`, `STORE built NAME IMAGE BASE-NAME`, `STORE edges PARENT ROOT` | fetches published images with their signatures, takes over an image that was built here, and makes test versions (works, never starts, fails its check, too big, wrongly signed, other keys, ...) signed with keys made here |
| `registry.py` | `STORE PORT CONTROL-PORT CERT KEY` | the registry, which can go away, answer with errors, stop in the middle of a download, or fall silent on request |
| `install-disk.sh` | `STORE NAME ROOT DISK.raw [SIZE]` | installs version NAME (unpacked at ROOT) into a raw disk, in 8 to 13 minutes |
| `soft-disk.sh` | `STORE INSTALLED.raw DISK.raw` | makes such a disk ready for soft PCs |
| `soft-edge.py` | `list`, `run ... CASE...`, `shell ...` | the cases on soft PCs, several at a time |
| `vm-disk.sh` | `DISK OUT.raw` | turns a soft PC's disk into one for a whole PC (SELinux labels, `/boot/efi`, the key file): an update is loaded in two minutes, and its starts are seen with the real firmware |
| `key-screen.py` | `VM VISIT...` | a person at a VM that does not trust the kernel's key: waits at, cancels or uses the blue screen, as often as asked |
| `cutpoints.py` | `BASE.raw LOG` | looks at every single write of a whole PC's disk log (`LAB_DISK_LOG=FILE lab/vm-start.sh ...`): would the PC still start if the power went out there? |

## The whole PC, step by step

As root. `STORE` is a folder with 25 GB free. Every step was run on 2026-12-22 on Ubuntu 24.04; the packages are `qemu-system-x86 qemu-utils ovmf swtpm
swtpm-tools podman buildah skopeo gdisk mtools btrfs-progs xorriso rpm createrepo-c` and pip's `virt-firmware`.

1. The image: `python3 lab/cloud/images.py $STORE pull 0.1.8 tgos:0.1.8`, and unpack it (`podman pull oci:...`, then `podman image mount`). To test this
   checkout, build it first: `lab/image-build.sh` takes 3 minutes here, then `images.py $STORE built NAME IMAGE 0.1.8`.
2. A certificate for `ghcr.io` of a CA made here, as `$STORE/ca/{ca.crt,srv.crt,srv.key}`, and an SSH key pair, `$STORE/lab.pub`.
3. `lab/cloud/install-disk.sh $STORE 0.1.8 $ROOT disk.raw`.
4. The VM, as in the lab: `lab/vm-create.sh tgos-dev --base disk.raw`, with `OVMF_DIR` at firmware files named as Fedora names them and a variable store
   in which the kernel's key is enrolled already (`virt-fw-vars --add-mok`).
5. `LAB_ACCEL=tcg lab/vm-start.sh tgos-dev`. The first start sets the hardware up and restarts by itself: 25 minutes. Then `lab/vm-ssh.sh tgos-dev`
   works as in the lab, and `sudo tgos status` says `met_on_virtual_tpm`.

What to know:

- Commands inside have to wait longer. `LAB_SLOWER=10 lab/edge-cases.py` multiplies its limits, and the installed disk has longer limits for devices.
- QEMU 8.2.2 with the lab's IOMMU sometimes ends with a segmentation fault here, with UEFI and with SeaBIOS. For a case that does not need the IOMMU, `LAB_IOMMU=off` turns it off.
- More than one CPU is risky (`vm-create.sh --cpus 1`). With three, one start of four ended in a kernel panic ("Oops: int3" in `bpf_lsm_file_open`): the
  kernel changes its own code while another emulated CPU runs it. The PC restarted by itself after 30 seconds, as D-130 wants.
- This machine's kernel reads no partition table, no FAT and has no fs-verity: `install-disk.sh` works around all three and says so at each place.
- `df` misleads: when the disk is full, the VM's disk breaks. Keep 5 GB free.
