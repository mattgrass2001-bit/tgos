# A protected start that lacks a parameter says so, and a player's blocked driver stays blocked (E-922)

For version 0.9, 2026-12-24. Levels: UNIT, and VIRTUAL for the drivers and the spellings (a small VM with the base's kernel 7.3.9-ogc1.1, systemd 262, udev and modprobe; QEMU without KVM). On 2026-12-29 the whole image followed in a virtual PC (E-927, [below](#on-a-whole-virtual-pc-e-927)). No real PC was started.
The decision is [D-472](../../../docs/decisions.md#d-472), the known issues are KI-552 and KI-553 in [known-issues.md](../../../docs/known-issues.md).

## A missing parameter (KI-552)

`each-word.py` takes each of the 19 words of `data/protected-kargs.conf` out of a start with Protected Gaming Mode's mark, and prints what changes in the checks, on the PC and at a verifier.

- [Before](each-word-before.txt): without `efi=disable_early_pci_dma`, `proc_mem.force_override=ptrace`, `ima_policy=critical_data` or `module_blacklist=ryzen_smu` no status and no text changed. Without eight others on the PC, and six at a verifier, only a text did.
- [After](each-word-after.txt): PM-1 warns for each of the 18 words beside the mark and names it. No verdict changed.

The test's start has no list of modules, so K-12 is `unknown` there. On a start whose modules are all listed, K-12 warned already when `ima_policy=critical_data` was missing.

### A word with a value that does nothing

An independent review found that PM-1 took each value apart at both `,` and `|`, whatever the parameter. So `proc_mem.force_override=ptrace,x`, `efi=disable_early_pci_dma|x`, `ima_policy=critical_data,x` and `module_blacklist=ryzen_smu|x` counted as there,
on the PC and at a verifier, although the kernel ignores them. PM-1 now takes each value apart as the source of Linux 7.3.9 does it: `efi=`, `module_blacklist=`, `lsm=`, `intel_iommu=` and `amd_iommu=` at a comma, `ima_policy=` at `|` or a space, and every other one not at all. A yes or no is known by its spelling, as the kernel's `kstrtobool()` and systemd's `parse_boolean()` know it.
`proc_mem.force_override=never` is stricter than TGOS's `ptrace` and is not called missing. A `module_blacklist=` of more than 1,024 characters, which the kernel refuses, counts as missing.

`spellings.py` starts the VM four times and asks the kernel itself ([output](spellings.txt)): is a write into read-only memory through `/proc/self/mem` refused, does IMA record the kernel's version, does a driver load, which security modules run? For all 16 spellings the kernel and PM-1 agree.
`efi=` was only read in the source: the kernel's EFI stub takes it, and the VM starts without UEFI firmware.

### A later word, and a yes in another spelling

The review of this change together with the seven other ones found two more. The kernel writes each `sysctl.` word in turn, so with `sysctl.kernel.yama.ptrace_scope=0` behind TGOS's `=1` every program may read another one's memory, and PM-1 passed. Only K-9 said that the running value is 0, without the word or the way to remove it. And `iommu.strict=y` was called missing.

`last-number.py` starts the VM nine times and reads the nine values that the kernel then has ([output](last-number.txt)). For all 81 the kernel and PM-1 agree. `yes-or-no-in-systemd.py` asks `parse_boolean()` in the base's own systemd library about 20 values of `systemd.import_credentials=` ([output](yes-or-no-in-systemd.txt)): the same. Of `ptrace_scope`, `kptr_restrict`, `dmesg_restrict` and `perf_event_paranoid` the last number that the kernel accepts counts, but nothing lowers a
`ptrace_scope` of 3. `kexec_load_disabled=1` and `unprivileged_bpf_disabled=1` cannot be taken back. PM-1 and `tgos mode status` name the later word and give the command that removes it.

Another review tried to break this part, with about 18,000 values written in the VM and 32 more lines. It found three gaps, and all are closed:

- The kernel refuses `0x0x1` and any number of 21 or more characters. PM-1 took both. The three last starts of `last-number.py` have such numbers.
- A last `lsm=` without `yama` leaves no `ptrace_scope` in the kernel at all, and PM-1 still counted `ptrace_scope=1` as there.
- `rpm-ostree kargs --delete=` takes away the first word that is the same. With `=0` twice on the line, one command was not enough. PM-1 and `tgos mode status` now give it once for each time that the word stands there.

## Two lists of blocked drivers (KI-553)

`two-blacklists.py` starts the VM with a network card (e1000e) seven times ([output](two-blacklists.txt)):

| Kernel command line | The card's driver, by udev | `modprobe e1000e` | `modprobe wireguard`, which needs the blocked `udp_tunnel` | `insmod` by root |
|---|---|---|---|---|
| `module_blacklist=e1000e,udp_tunnel`, a player's own word | not loaded | refused by the kernel | refused | refused by the kernel |
| the same, with `module_blacklist=ryzen_smu` behind it | **loaded** | loaded | loaded | loaded |
| the same, with `tgos-keep-blacklist.service` in the initramfs | not loaded | refused | refused | **loaded** |
| `module_blacklist=ryzen_smu` alone, with the unit | loaded | loaded | loaded | loaded |
| after K-6's command, without the unit: both words, and behind them `module_blacklist=ryzen_smu,e1000e,udp_tunnel` | not loaded | refused by the kernel | refused | refused by the kernel |
| after K-6's command, in General Mode: the player's word, and behind it the same third one | not loaded | refused by the kernel | refused | refused by the kernel |
| the advice before the review: `modprobe.blacklist=e1000e,udp_tunnel module_blacklist=ryzen_smu`, with the unit | not loaded | **loaded** | **loaded** | **loaded** |

The unit ended before udev began. In the third row root can still load the driver with `insmod`, which does not ask `modprobe`.

- **What K-6 says.** On a PC where the unit's file in `/run/modprobe.d` names all of the player's drivers and none of them is loaded: TGOS keeps them blocked, and nothing needs to be done. Without that file, for TGOS's own `ryzen_smu` behind which another word stands, and at a
  verifier: `sudo rpm-ostree kargs --append=module_blacklist=ryzen_smu,NAMES`. It adds a word and takes none away. The review had shown that the first advice, `modprobe.blacklist=`, leads to a weaker block than doing nothing (last row).
- **A driver that is part of the kernel itself** (`usb_storage`, for example) is not stopped by any list. The first version said that TGOS keeps it blocked. Now K-6 reads the list of the kernel's package (`modules.builtin`) and says on the PC that a list of blocked drivers does not stop it.
- **Why not a file in `/etc/modprobe.d`.** TGOS's initramfs is part of the image and does not have the PC's `/etc`, so a driver that loads there (a graphics driver, for example) would not be held back. K-14 would count the file as a changed setting, and root's `insmod` would get past it.
- **The end of the line.** `rpm-ostree kargs --append=` calls `ostree_kernel_args_append()` (read in its source). The base's own `libostree` puts a word last there, also when the same word stands further in front (`last-word.py`, [output](last-word.txt)).
- **The name of the file.** `modprobe` takes the first `install` line for a name, in the order of the files' names. The base has lines of its own for `nf_conntrack` and `snd_pcm`, and with the name `tgos-module-blacklist.conf` these came first and let both in (the base's own `modprobe` in a dry run,
  found by the second review). With `00-tgos-module-blacklist.conf` all of them end at `/usr/bin/false`.
- **`/usr/bin/false`.** The `install` lines call it. The base's initramfs does not have it, so TGOS's dracut module now brings it, and the image build stops when it is missing. Without it the drivers stayed out as well, because the call failed (seen in the review).

## The tests on the old code

Before the review of all parts together, [140 of the 172 cases failed](tests-on-the-old-code.txt) on the code before the change (`ae80e48f`); with the cases of the two later reviews it is 229 of 261. The others are the cases in which nothing is wrong, the start without TGOS's mark, and one that only a planted fault breaks. 39 cases fail on the first version of the change, the one that the independent
review read.

Faults were planted in the changed lines, one at a time. The last review planted 81 in the newest lines: 55 were noticed, 21 of the other 26 have a case since, and two change nothing that anybody could see. Before that it was 21 in the first version (18 noticed), 31 by the review (28 noticed) and 29 in the corrected lines (all noticed). For each of the six that went unnoticed there is a case now. Three of those were found by the review: a wrong folder or a wrong command line in the
script's own defaults, and K-6's advice about the drivers beside another word that counts.

## On a whole virtual PC (E-927)

On 2026-12-29 an image was built from this branch and installed in a virtual PC on GitHub's machine with KVM. The case `a-players-own-start-options` of `lab/edge-cases.py` passed all 16 checks ([output](vm/whole-image.txt)), in Protected Gaming Mode and with four starts:

1. As installed, PM-1 and K-6 pass, and nothing is said of the guards.
2. The real `rpm-ostree` puts `module_blacklist=i2c_i801` in front of TGOS's word and takes `proc_mem.force_override=ptrace` away. The kernel's own list has only `ryzen_smu`. The start does not load `i2c_i801`, and neither does `modprobe`: the unit of the initramfs has written its file, and the file is there in the running system.
   K-6 says that TGOS keeps the driver blocked, and PM-1 names the missing parameter.
3. root loads the driver from its file, which nothing prevents yet. K-6 then no longer says that it is blocked, and gives its command. The case runs that command and `ujust tgos-restore-parameters`, and masks `tgos-kernel-guards`. After the restart the kernel refuses the driver for root too ("Operation not permitted"), PM-1 and K-6 pass,
   and `tgos status` names the masked guard with its command ([E-924](../guards-off/README.md)).
4. Without the player's words and with the guard back, the driver is loaded again and nothing is said.

Four other cases that touch the same parts passed on images from the same commit, 120 checks: the guards of the kernel, devices at a locked PC, `ryzen_smu`, and the memory of games ([output](vm/four-other-cases.txt)).

The developer build `dev-g598eb3a` of the same day has these repairs together with console mode and other finished work (#422, #424). It passed the same five cases, 136 checks again (E-928, [output](vm/joined-build.txt)).

## What was not shown

- Any real PC **[UNTESTED]**.
- A command line that `bootc` makes from the two versions at an update, with a player's own word in it: its stand-in in the tests gives the boot entry **[UNTESTED]**.
- `efi=disable_early_pci_dma|x` in a kernel that starts through UEFI, and a driver that would load in the initramfs already **[UNTESTED]**.
- A PC that builds its own initramfs does not have the unit; there K-6 names the drivers that the kernel does not refuse and gives the command.
