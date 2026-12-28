# The Bazzite base for the version after 0.1.9, compared with the old one (E-479)

2026-12-22. TGOS 0.1.8 and 0.1.9 stand on Bazzite 45.20261207 (kernel 7.3.6-ogc4.1, GRUB 2.12-83). The version after 0.1.9 is to stand on Bazzite 45.20261221 (kernel 7.3.9-ogc1.1,
GRUB 2.12-84), desktop and NVIDIA (open modules). [D-225](../../../../docs/decisions.md#d-225) says why 0.1.9 does not wait for it. This is the comparison that
[Changing the base](../../../../docs/build-and-test.md#changing-the-base) asks for. It was made on a machine of GitHub, in containers. The comparison itself started nothing as a PC; `vm/` came later.

| File | What it holds |
|---|---|
| `identity.txt` | The four bases, pulled by digest, with Universal Blue's signature checked |
| `packages-desktop.txt` | Every package that came, went or changed, desktop |
| `kernel-config.diff` | The kernel's configuration, old against new |
| `reviews.md` | What was read in the rest of the base, and what TGOS changed because of it (E-500) |
| `vm/` | What VMs showed on this base ([list](reviews.md#what-the-vms-showed); VIRTUAL) |
| `bootupd-record.txt`, `hori-nodes.txt`, `hdmi-sound.txt` | The base's own programs on what E-500 changed or decided |
| `kexec/` | The answers of N-06 on the new kernel: the PC before and after the kexec, the kernel that was started, `tgos status` and `tgos attest` (E-502, VIRTUAL, [run 51197138303](https://github.com/mattgrass2001-bit/tgos/actions/runs/51197138303)) |
| `icons.txt` | Which icons KDE's own program finds in the bases of 0.1.9 and 0.1.10, before and after the build's repair (E-522) |
| `kernel-flaws-7.3.9.txt`, `kernel-flaws-7.3.6.txt` | The published flaws that the kernel still has by the kernel project's records, and in which of its parts (E-541, `tools/kernel-flaws.py`); for 7.3.6 only the counts |
| `builds.txt` | Both editions built with every check: what each check printed (UNIT, [run 51176522008](https://github.com/mattgrass2001-bit/tgos/actions/runs/51176522008)) |
| `comparison.tar.xz` | The full output: one file for each section, both package lists, the modules with their signers, the kernel's functions and symbols (SHA-256 `132d04165732c9cbd3ea994ab8a007e6ce6aa7be503cb292bd6084a0af192f8d`). Two texts were replaced in it: the build machine's folder `/home/runner/work/tgos/tgos` by `/home/user/tgos`, and the `@` in Universal Blue's address by ` at ` |

To run it again, write `bases compare-bases 0.1.8` into `lab/github/request.txt` on a `wip/` branch
([how](../../../../docs/build-and-test.md#the-lab-on-githubs-machines)). This output is from [run 51108617820](https://github.com/mattgrass2001-bit/tgos/actions/runs/51108617820).

## What is the same

- shim (16.1-7), MokManager, fallback, the key that signs Universal Blue's kernels, and the signer of the modules. Users keep their enrolled key.
- systemd, bootc, ostree, rpm-ostree, bootupd, dracut, podman and uupd, with the units, timers and uupd's files that TGOS steers.
- The policy for signed images, the kernel parameters that the base brings (`quiet rhgb`), and the parameters that TGOS's build makes from the kernel.
- The kernel's configuration, except its version and one line about a USB part of Google's chips.
- The machine code for lockdown, module signatures, kexec, IMA, the command line's parser and AMD's IOMMU. Of 92,453 functions that both kernels have, 88,446 have the same code,
  1,493 differ only in offsets and 2,514 changed. In `intel_iommu_init` only an offset changed. Linux 7.4's change for AMD's graphics chips (`bf5bdfd1f8d4`) is not in it.

## What changed, and what it means

| Change | What it means |
|---|---|
| Kernel 7.3.6 to 7.3.9 | Has the fix for CVE-2026-145930 ("Dirty Wrap", [KI-261](../../../../docs/known-issues.md)), read in `tls.ko` ([E-478](../../../fixes/closed-modules/README.md)) |
| GRUB 2.12-83 to 2.12-84 | Fedora's fixes for 16 published flaws ([D-183](../../../../docs/decisions.md#d-183)). Both builds stand in `data/reference` already. bootupd's record in the base still names the old one; the build corrects it ([D-230](../../../../docs/decisions.md#d-230)) |
| **The driver for Fanatec wheels is gone** (`kmod-hid-fanatecff`) | The new kernel has nothing in its place. Whoever has such a wheel loses the driver that TGOS 0.1.8 and 0.1.9 bring for it. No wheel was tried. The release notes must say it |
| **Bazzite's updater keeps its settings elsewhere**: `/usr/share/bazzite-updater/config.ini`, before `/etc/bazzite-updater/` | TGOS turns two of its pages off there. The build stopped. `update-source.py` now looks in every folder that the updater reads, and stops unless exactly one has the file |
| greenboot 0.16.6 to 0.16.7 | It decides whether a start was good and goes back after four bad ones. Its program and one unit changed ([what](reviews.md#greenboot-0167)). The cases about updates must run on it before a release |
| 2,638 packages to 2,451: 16 came, 203 went, 503 changed | Most that went are the C++ compiler and packaging macros. OpenSSL, curl, glibc, nss, sudo, shadow-utils, Python and SELinux's policy have newer builds |
| `bazzite-hardware-setup` 91 to 93 | One more handheld (OneXPlayer F1 Pro) gets the parameters for its screen; `thermald` is off on handhelds; a fix for AMD's BC-250. None of its words breaks a rule of K-6 |
| `/usr/lib/kernel/install.conf` has no `layout=ostree` | TGOS does not use `kernel-install` for its boot entries |
| Two more programs run with root's rights (`ksu`, a helper of the SPICE client) | The build takes the rights away ([D-231](../../../../docs/decisions.md#d-231)) |
| ujust: the two recipes for "global FSR 4" went, one for Amethyst came | TGOS replaces none of them |

## The kernel's tables

[D-127](../../../../docs/decisions.md#d-127) asks for three, in `tests/fixtures/kernel/`: the words that the kernel looks up outside its parameter tables, its initcalls, and every word
that changed a protection when the kernel was started with it. The last one is the sweep: one start for each word and each kind of IOMMU, in VMs on GitHub's machines (VIRTUAL).
158 words changed something, 151 on the old kernel, and 150 on both. No word is judged otherwise than before, and none needed a new rule
([the comparison](../../../fixes/real-pc/kernel/compare-7.3.6-ogc4.1.fc45.x86_64-7.3.9-ogc1.1.fc45.x86_64.txt)). All eight that are new concern the processor's own protections: GitHub's
machines have other processors than the lab. The one that is gone, `ima_policy=critical_data`, stands on the protected line now, so adding it changes nothing.

## The first run, and what it missed

The [first comparison](https://github.com/mattgrass2001-bit/tgos/actions/runs/51103205249) ended with success although the image could not be built on the new bases: its output had
"No such file or directory" for the updater's settings, in the middle of 1,800 lines. The build in a VM found it. The parameters came out empty for three of the four bases,
because the comparison wrote all four files into one folder, where `gen-kargs.py` reads the others as the base's own. Both are repaired, and the comparison now ends
with an error when it finds something that stops the build.

## What the comparison did not see

The script listed files and packages. It did not say that bootupd's record names another GRUB than the image has, that programs with root's rights came, or that hardware numbers lost
their driver. Readers found these (E-500, [reviews.md](reviews.md)). `lab/compare-bases` prints all three now.

## After a kexec, the new kernel ignores the event log

Until 7.3.7 a kernel started by kexec still read the TPM event log of the PC's start. Since 7.3.8 it ignores it on purpose, because the memory that holds the log may
be overwritten by then ("efi/tpm: Allocate the event log from EFI loader data again", [change log of 7.3.8](https://cdn.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.3.8)). TGOS starts no
kernel by kexec, and Protected Gaming Mode forbids it. The suite's test N-06 does it from General mode, as an attacker would. On the new base the answer is still no, for another
reason: `tgos attest` stops with "cannot read the firmware's event log", and `tgos status` says `not_met` with MB-1, K-2, K-3 and K-4 failing. PCR 8 is the same before and after
([kexec/](kexec/), VIRTUAL). IO-1 passes, which the test had not expected: without a measured line that check judges the running IOMMU, and says so. The advice under MB-1 blamed the
firmware, which is wrong after a kexec ([KI-282](../../../../docs/known-issues.md)).

## Not shown

- No PC has run this base. What was seen in VMs stands in [reviews.md](reviews.md#what-the-vms-showed) (updates, power losses, GRUB), in [closed-modules/wider](../../../fixes/closed-modules/wider/README.md) and in [kernel-surface](../../../fixes/kernel-surface/README.md) (Steam, a Proton).
- The change logs were read for flaws that a program without root can use (E-478), not commit by commit.
- NVIDIA: compared as files only, not started.
