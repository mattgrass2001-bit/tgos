# Protected Gaming Mode

Protected Gaming Mode is the **default** way TGOS starts (decision D-003). It turns on every kernel protection that
Epic's Easy Anti-Cheat (EAC) Linux v2 asks for, and the TPM measures the parameters that request them. A second boot
entry, **General (developer) mode**, starts the same signed system without those parameters. Use it for undervolting and
other hardware-control tools, kexec or kernel debugging. It never meets Epic's requirements.

Players: read §3 (what stops working, and which kernel parameters of your own make the check fail), §4 (switching) and
§6 (recovery). §1, §2 and §7 explain every parameter and restriction for maintainers. The restrictions were checked
against the kernel sources in [research/R6](../research/R6-kernel-security.md).

> **Validated on virtual hardware. On physical hardware, one PC is shown ([status](status.md)).** In a VM, TGOS 0.1.7 in Protected Gaming Mode gets `met_on_virtual_tpm`,
> the best possible result on a virtual TPM, from its local check and from remote attestation (DEVELOPMENT.md E-057, also
> for a system installed from the unattended lab ISO, [judgement](../evidence/M5/0.1.7/iso/judged-install.txt)). A 0.1.5 system installed by hand from the delivered ISO gets it from
> its local check (E-052). So does a 0.1.6 system installed by hand from the delivered ISO (E-055,
> [record](../evidence/M5/0.1.6/by-hand/README.md)). Both times this was automated input ([what that means](overview.md#method)), no
> human tester. On the physical PC (Intel PTT) a person installed 0.1.7 by hand next to Windows. There the local check after the login
> gives `met`, and so does an attestation signed by the real TPM, with the verifier on the same PC (E-064, [record](../evidence/physical/first-start-2026-12-10.md)).
> All other tests in this document, General mode and going back included, ran on virtual hardware only, unless the text names the physical PC.
> The check is TGOS's own; Epic decides for itself.

---

## 1. The parameters

The canonical list is [`data/protected-kargs.conf`](../data/protected-kargs.conf); the image ships it as
`/usr/lib/bootc/kargs.d/10-tgos-protected.toml`. Every parameter is on the kernel command line, so GRUB measures it into
**PCR 8** (`EV_IPL` `kernel_cmdline:`). A verifier reads it from the TPM-quoted event log, *not* from the running system
([research/R4 §F5.7](../research/R4-tpm-measured-boot.md)). `@LSM@` is replaced at image-build time with the kernel's
own `CONFIG_LSM` list, with `lockdown` and `bpf` added if they are missing.

| Parameter | EAC req / TGOS check | What it does | Measured where |
|---|---|---|---|
| `lockdown=integrity` | EAC-6 / **K-3** | Raises the lockdown LSM to *integrity*: blocks the kernel-tampering paths in §2. One-way (can only rise). | PCR 8 |
| `module.sig_enforce=1` | EAC-1 / **K-2** | Rejects unsigned modules and modules signed with an unknown key. Can only be switched on. With Secure Boot on, this kernel does it anyway; the parameter makes it part of the measurement. | PCR 8 |
| `sysctl.kernel.kexec_load_disabled=1` | EAC-7 / **K-4** | Disables `kexec_load` **and** `kexec_file_load` (and kdump) from before init runs; one-way. Stops booting a different kernel while the PCRs still describe this one. | PCR 8 |
| `intel_iommu=on` | EAC-5 / **IO-1** | Turns on Intel VT-d (Fedora-config kernels leave it **off** by default, [R6 §F9](../research/R6-kernel-security.md)). No effect on AMD. | PCR 8 |
| `amd_iommu=force_isolation` | EAC-5 / **IO-1** | Forces per-device isolation on AMD even for devices that report they don't need it, and refuses ATS, with which a card sends ready-made addresses that the IOMMU does not check ([D-333](decisions.md#d-333)). No effect on Intel. IO-1 asks for it from the version after 0.1.10 on. | PCR 8 |
| `iommu.passthrough=0` | EAC-5 / **IO-1** | Makes a **translated** (DMA) domain the default, never identity/passthrough: every device reaches only the memory its driver mapped. | PCR 8 |
| `iommu.strict=1` | TGOS **IO-2** | Strict IOTLB invalidation; removes the lazy-flush window where a stale DMA mapping lingers. | PCR 8 |
| `efi=disable_early_pci_dma` | EAC-5 (hardening) | Clears PCI-bridge bus-master bits in the EFI stub, closing the early-boot DMA window before the IOMMU is up. | PCR 8 |
| `lsm=@LSM@` | EAC-8 / **K-5** | Makes the requested LSM set, including `bpf`, part of the measurement. | PCR 8 |
| `sysctl.kernel.yama.ptrace_scope=1` | TGOS **K-9** | Restricts `ptrace`/`process_vm_*`/`/proc/pid/mem` attach to descendants, and to processes that named the tracer with `PR_SET_PTRACER`. Scope 2 was tested and breaks Wine (§3.1). It holds neither root nor, for a game in a container, the person's other programs ([KI-385](known-issues.md)); the guard in §2 does. | PCR 8 |
| `proc_mem.force_override=ptrace` | hardening; the version after 0.1.10 | Only a debugger that is attached writes to read-only memory, such as code, through `/proc/pid/mem`. The kernel's own default since Linux 7.1; Bazzite's kernel is built with `always` ([D-347](decisions.md#d-347)). | PCR 8 |
| `sysctl.kernel.kptr_restrict=1` | TGOS **K-9** | Hides kernel pointers in `/proc` (anti-KASLR-leak). | PCR 8 |
| `sysctl.kernel.dmesg_restrict=1` | TGOS **K-9** | Restricts the kernel log to `CAP_SYSLOG`. | PCR 8 |
| `sysctl.kernel.unprivileged_bpf_disabled=1` | TGOS **K-9** | Disables unprivileged `bpf()` irrevocably (hardening; no effect on root). | PCR 8 |
| `sysctl.kernel.perf_event_paranoid=2` | TGOS **K-9** | Restricts unprivileged users to user-space measurements of their own tasks. | PCR 8 |
| `systemd.import_credentials=no` | TGOS **K-6** (since 0.1.9) | systemd imports no system credentials: not from the SMBIOS type 11 OEM strings that firmware sets, not from qemu's fw_cfg, the initrd or the command line. Such credentials (`systemd.extra-unit.*`, `systemd.unit-dropin.*`) add units and drop-ins that the measured command line does not show ([KI-146](known-issues.md), [D-122](decisions.md#d-122)). K-6 counts a word that switches the import back on; the General entry imports as before. **[UNTESTED]** in a booted VM or on a real PC. | PCR 8 |
| `ima_policy=critical_data` | TGOS **K-12** (since 0.1.9; shown, not counted) | IMA also records critical data: the kernel's version as entry 1 of its list and the digest of every module loaded from memory (`init_module`), so K-12 covers those modules and can say `pass` ([D-133](decisions.md#d-133)). The Secure Boot rules that record module files and kexec kernels stay. It also records SELinux's state and each device-mapper mapping's name and UUID (an encrypted volume's LUKS UUID, LVM names that somebody chose, disks unlocked later), which go to a verifier with the IMA list ([threat model §4.7](threat-model.md#47-privacy-a6)). Nothing is appraised or refused. **[UNTESTED]**: no start with the word has run | PCR 8; its records go to PCR 10 |
| `module_blacklist=ryzen_smu` | EAC-6 (hardening; the version after 0.1.10) | The kernel refuses this driver, for root too. It has a signature that the kernel trusts, and lets root write an AMD processor's registers, which the lockdown does not cover. The kernel keeps only the last `module_blacklist=` of its line, so a second one of your own would let this driver in again: use `modprobe.blacklist=` for others ([D-243](decisions.md#d-243)). | PCR 8 |
| `tgos.mode=protected` | TGOS **PM-1** | Marks the boot entry so verifiers and the dashboard can identify a protected boot. It also starts the enforcement services of §2. | PCR 8 |

The measured command line of an installed 0.1.7 system and the enforcement it produced (lockdown `[integrity]`,
`kexec_load_disabled=1`, 6 IOMMU groups, all of type `DMA`) are in
[evidence/M5/0.1.7/iso/tgos-iso-install.txt](../evidence/M5/0.1.7/iso/tgos-iso-install.txt) **[VERIFIED, virtual]**.

### 1.1 Why *integrity*, not *confidentiality*

Lockdown has a stronger *confidentiality* level. TGOS uses **integrity** deliberately: confidentiality withdraws
`bpf_probe_read_kernel`, which libbpf's `BPF_CORE_READ` depends on, and therefore most eBPF programs, very likely EAC's
own ([research/R6 §F1.3](../research/R6-kernel-security.md), [research/R1 §2.7](../research/R1-eac-linux-v2.md)). Epic
specifies integrity; the check in Epic's own launcher ([record](../evidence/M7/eac/launcher-check/README.md), E-068) and the
community tool EacReadyChecker both fail confidentiality.

### 1.2 What the verdict counts

`tgos status` ends with one line, "EAC Linux v2 platform requirements", and `MET`, `MET_ON_VIRTUAL_TPM` or `NOT_MET`. It
counts (decision D-009):

- the 12 checks for Epic's published list: TPM-1, MB-1, MB-2, SB-1 to SB-3, K-1 to K-5, IO-1;
- **K-6**: no parameter on the measured command line that weakens the system or takes control of the boot (§3.3);
- **PM-2**, on protected boots only: the runtime enforcement of §2 is in force;
- **K-10** (since 0.1.9; [D-106](decisions.md#d-106)): the kernel and the initrd are those of a
  published TGOS release (§3.3). In the version after 0.1.10 a start without `tgos.mode=protected` is `NOT_MET` for that reason alone
  ([D-330](decisions.md#d-330)); up to 0.1.10 the check does not apply there.

One counted check that fails, or that cannot be decided, makes the verdict `NOT_MET`. The other rows (for example K-7,
K-9, IO-2, and since 0.1.9 K-11, the pinned deployment of §2, K-12, the kernel modules IMA recorded, K-13, the
security state the initrd measured, SB-5, the published fixes the GRUB build lacks, and for the version after 0.1.10 K-14, the changed local settings, and K-15,
the published repairs the kernel lacks) are information. The dashboard marks the counted rows `COUNTS IN VERDICT`.

---

## 2. What is restricted in protected mode

Checked against the lockdown-integrity reason list ([research/R6 §F1.2](../research/R6-kernel-security.md),
`enum lockdown_reason`) and the sysctls above.

**Blocked by `lockdown=integrity`:**
- loading **unsigned / unknown-key kernel modules** (`MODULE_SIGNATURE`; a key you enrolled as a MOK counts as known);
- `/dev/mem`, `/dev/port` (`DEV_MEM`) and `/dev/efi_test` (`EFI_TEST`);
- all of **`kexec_load`**, and `kexec_file_load` of unsigned images (`KEXEC`);
- **hibernation / suspend-to-disk** (`HIBERNATION`); suspend-to-RAM still works;
- **direct PCI config access** (`PCI_ACCESS`), **`ioperm`/`iopl`** (`IOPORT`);
- **MSR writes** via `/dev/cpu/*/msr` (`MSR`);
- ACPI table/RSDP override, device-tree edits, serial reconfig, mmiotrace, unsafe module parameters;
- `debugfs` attribute changes / ioctl / mmap (`DEBUGFS`);
- `bpf_probe_write_user` (`BPF_WRITE_USER`); kgdb/kdb writes.

**Blocked by the sysctls:**
- **`kexec_load_disabled=1`**: `kexec_load` *and* `kexec_file_load`, and the kdump crash kernel (so **no kdump**);
- **`ptrace_scope=1`**: same-user `ptrace`/`process_vm_readv`/`/proc/pid/mem` attach to anything but a descendant
  (or a process that allowed it with `PR_SET_PTRACER`, or one in a container that the same person started, [KI-385](known-issues.md));
- `perf_event_paranoid=2`, `dmesg_restrict=1`, `kptr_restrict=1`, `unprivileged_bpf_disabled=1`.

**Blocked by the guard of the memory** (the version after 0.1.10, [D-345](decisions.md#d-345)): the same ways into another program's memory, for **every** program, also with `sudo`, and for games in Steam's container. Only a program that
started the other one, or that the other one named (Wine's server), gets in. The initramfs puts the guard in before the installed system starts, and measures whether it holds; nobody can take it out before the PC is off. Crash reports, `ps`, `lsof` and task managers work as before. It also refuses every mount of debugfs, where AMD's graphics driver shows root the card's memory
in files that the lockdown lets through ([D-348](decisions.md#d-348)). VIRTUAL (E-670, E-673). It is not a
wall around the game: [what an administrator can still do](../evidence/fixes/memory-guard/README.md#what-an-administrator-can-still-do).

`tgos-protected-hardening` also sets `dev.tty.ldisc_autoload=0` at boot, so normal users cannot make the kernel load TTY
line-discipline modules. This value is not on the kernel command line and not measured. On `dev` it holds for every start, also in
General mode ([D-221](decisions.md#d-221)).

The measured values stay in force after boot. `tgos-protected-sysctl` applies them again after the system's own sysctl files
(Bazzite would otherwise lower `ptrace_scope` to 0) and writes them to `/run/sysctl.d/99-tgos-protected.conf`. A later
`systemctl restart systemd-sysctl`, which `ujust reisub` runs, therefore keeps them **[VERIFIED, virtual]**
([evidence](../evidence/M5/0.1.7/runtime-checks.txt), step b). Your own file in `/etc/sysctl.d` does not win over a measured
value at boot or at such a restart. Root can still change most of the values later, for example with `sysctl -w`. PM-2 then
fails and names the value; `sudo systemctl restart tgos-protected-sysctl.service` or a reboot restores it.

**Blocked by the IOMMU domain-type lock** (`tgos-protected-hardening`, [threat-model.md R2](threat-model.md)):
CAP_SYS_RAWIO is removed from the capability bounding set early in every protected boot, so no process started
afterwards, root included, can switch an IOMMU group to passthrough (`/sys/kernel/iommu_groups/*/type`). Since
0.1.9 ([D-129](decisions.md#d-129); UNIT, **[UNTESTED]** in a VM) TGOS's initramfs removes it first, before udev and
the boot splash. Under lockdown
most other uses of CAP_SYS_RAWIO are blocked anyway. What is lost on top:
- raw ATA/SCSI commands, so SMART data of SATA disks and `hdparm` settings, and MSR *reads* (`turbostat`). This comes
  from the kernel source; for SMART it was seen on the development PC (E-121), the rest was not tested. Since 0.1.8 (D-056;
  the read seen at nine starts of one PC, E-340) a unit reads the SATA disks' health once at each start, just before the drop, and ends before it
  (since 0.1.9, D-129, in the initramfs, before the drop there);
- programs installed with a **forced** `cap_sys_rawio` file capability (`getcap` shows `cap_sys_rawio=ep`). They do not
  start at all, even for root (DEVELOPMENT.md E-040; Fedora's `cyclictest` is one). No program in the TGOS images has
  it (both 0.1.1 images were scanned).

**How you see that the enforcement runs.** Check PM-2 of `tgos status` looks at the running system: the lock of this boot
is active, neither `tgos-protected-hardening` nor `tgos-protected-sysctl` is masked or failed, no process from before the
lock still holds the capability, and the measured sysctl values are unchanged. Up to 0.1.8 the boot splash holds the
capability until the login screen appears, so run `tgos status` after logging in (since 0.1.9 the initramfs removes it before
the splash starts, D-129). Up to 0.1.7 TGOS's own check during the start could come too
early: on the one physical PC it said `NOT_MET` because of the splash, and the dashboard shows that until the next check (E-064,
[record](../evidence/physical/first-start-2026-12-10.md)). Since 0.1.8 that check waits for the processes that were recorded at
the lock to end, 15 s at most; one that stays still fails PM-2 **[VERIFIED, virtual]** (E-073,
[record](../evidence/fixes/real-pc/status/README.md)). A `tgos status` typed while the splash still runs does not wait. A masked unit gives `NOT_MET` **[VERIFIED, virtual]**
([evidence](../evidence/M5/0.1.7/runtime-checks.txt), step a1). In remote attestation these facts are only what the
machine reports about itself: they can add a failure, but they never prove that the enforcement is in force.

**Deliberately *not* blocked by integrity:** kprobes, tracefs/uprobes and `bpf_probe_read_kernel` (blocking them needs
*confidentiality*, which TGOS avoids, §1.1), and most of perf. These kernel-introspection paths stay open to root.
Closing them while a game runs is the job of the anti-cheat's own eBPF LSM program; a TGOS baseline policy is
**[PLANNED]** ([research/R6 "Engineering implications" §4](../research/R6-kernel-security.md)). See [threat-model.md
R5](threat-model.md). Integrity does not block `/proc/kcore` either, but opening it needs CAP_SYS_RAWIO, which the lock
above takes away. On 0.1.7 root cannot open it in protected mode and can in General mode **[VERIFIED, virtual]**
([protected](../evidence/M7/proton-tgos-0.1.7/protected.txt), [General](../evidence/M7/proton-tgos-0.1.7/general.txt), E-057).

**The deployment is pinned** (since 0.1.9, [D-115](decisions.md#d-115)). Once all of a version's files have fs-verity,
which `tgos-verity-migrate` gives them after a start or while an update waits for its restart ([D-214](decisions.md#d-214)), a protected start mounts the system with fs-verity required: a file
behind `/usr` that was changed cannot be read, and a start that cannot run the system's init restarts (§6). TGOS's
initramfs measures the mounted deployment into PCR 11. K-11 shows it and does not count ([D-121](decisions.md#d-121)).
Before that word it measures the start's security state (lockdown, security modules, module signatures, kexec, the
IOMMU groups), once no process holds `CAP_SYS_RAWIO`; K-13 shows it and does not count ([D-180](decisions.md#d-180)).
For the version after 0.1.10 this state decides K-2 to K-5, IO-1 and IO-2, whatever the PC reports ([D-219](decisions.md#d-219)).
In that version the start also counts how many settings in `/etc` and `/var` differ from the ones TGOS came with: added services, start
links, device rules and the like. A judge gets twelve numbers and no names; `sudo tgos status` names them on the PC itself. K-14 shows them and
does not count, because a printer's driver or a game's own anti-cheat is a change too ([D-335](decisions.md#d-335)).
General mode does not require fs-verity.

---

## 3. Practical impact on gamers

| You want to… | In protected mode | Do this instead |
|---|---|---|
| **Undervolt / set TDP** (ryzenadj, zenstates, MSR tools) | **Blocked**: lockdown forbids MSR writes and direct hardware access. This is why Bazzite "holds off" lockdown on handhelds ([research/R6 §F1.4](../research/R6-kernel-security.md)). | Use **General mode** for tuning; play in protected mode. |
| **Install a DKMS / akmods module** | **The same in both modes.** With Secure Boot on, the kernel refuses unsigned modules and modules signed with a key that is not enrolled, in General mode too ([suite report](../evidence/M6/tgos-dev-0.1.7/security-report.md), N-08b). If you enroll your own key as a Machine Owner Key (MOK), the module loads, but SB-3 fails and the verdict is `NOT_MET` until the key is removed (N-07). | Prefer the modules that TGOS and Universal Blue already ship signed. Otherwise decide: your module, or a met verdict. Remove the key before you play (`mokutil --delete`, confirmed in MokManager). |
| **VirtualBox** | Same as above: its `vboxdrv`/`vboxnetflt` modules are built and signed locally. | KVM/virt-manager, which uses modules of the kernel itself. |
| **GPU passthrough to a VM** (VFIO) | **[UNTESTED]**. `iommu=pt`, which many guides add, makes the verdict fail (IO-1, K-6). `vfio-pci.ids=` alone gives a warning that does not count. | Leave out `iommu=pt`, or use **General mode**. |
| **kdump crash dumps / kexec fast-reboot** | **Unavailable** (kexec disabled). | General mode. After a kexec `tgos status` says `not_met`, and since 0.1.10 (Linux 7.3.9) it names the missing measurement log; a full restart ends that (KI-282). |
| **Hibernate (suspend-to-disk)** | **Unavailable** (lockdown). Suspend-to-RAM is not blocked. | Suspend. **Do not hibernate in General mode either:** General is used for one start only, so the PC comes back in protected mode, which refuses the saved session, and unsaved work is lost. It needs a swap partition, which a normal installation does not have. |
| **Read SMART data of a SATA disk, use `hdparm`** | **Not while the PC runs**: udisks logs "SGIO v3 ioctl failed: Operation not permitted" every 10 minutes (up to 0.1.10; after it udisks is told not to ask, [D-384](decisions.md#d-384)), and smartd skips the disk (PHYSICAL, E-121). KDE's disk health warnings need the same access (not seen). Since 0.1.8, `tgos-disk-health` reads the health of every SATA disk that the kernel's ATA layer drives (not USB) once at each start, before the lock (since 0.1.9, D-129, in the initramfs, which takes the capability before udev), writes `/run/tgos-disk-health/disk-health.json` and shows a desktop warning for a disk that is failing or suspect (D-056; the read seen at nine starts of the development PC with 0.1.8, PHYSICAL, E-340; the warning on a real PC, and the initramfs's read of 0.1.9, are **[UNTESTED]**). `hdparm` not tested. | Look at the warning, or `cat /run/tgos-disk-health/disk-health.json` **[UNTESTED]**; for a full `smartctl` report, General mode **[UNTESTED]**. |
| **Attach a debugger to a program that already runs** (`gdb -p`, `strace -p`, `gcore`; also what `lsfd`, `lsns`, `nsenter`, `pldd`, `peekfd` and `criu` do with programs that they did not start) | Refused for a normal user (`ptrace_scope=1`), and in the version after 0.1.10 for root too ([D-345](decisions.md#d-345)). | Start the program from the debugger, or start General mode and attach with `sudo`. |
| **Tools that read a running game** (automatic splits, overlays that read its values, cheat tables) | Refused in the version after 0.1.10, with `sudo` too. Before, they reached games in Steam's container. | General mode. Many online games forbid such tools. |
| Run a tool installed with a forced `cap_sys_rawio` file capability (e.g. `cyclictest` from `realtime-tests`) | **Does not start**: "Operation not permitted", even as root (§2). | General mode; or, as root, run a copy without the capability (`cp /usr/bin/cyclictest /var/tmp/`, without `-a`, then run the copy). |
| Let **cardwire** (Bazzite's GPU manager) block a GPU, e.g. keep a laptop's discrete GPU off | **[UNTESTED]**. The daemon runs, but lockdown denies its eBPF programs the `bpf_probe_write_user` helper: 10 kernel-log lines "use of bpf to write user RAM is restricted" per protected boot (DEVELOPMENT.md E-041; the same on a `dev` build in a VM with KI-228 fixed, E-358). Whether GPU blocking still works needs a hybrid-GPU machine. | If GPU blocking matters on your laptop, compare both modes and report the result. |
| **Kernel debugging / flashing / `/dev/mem` tools** | **Blocked**. | General mode. |

### 3.1 `ptrace_scope` and Proton/Wine · **[RESOLVED: scope 1, by test]** (D-006)

`wineserver` performs cross-process memory access for Windows processes (`ReadProcessMemory`/`WriteProcessMemory`)
and relies on `prctl(PR_SET_PTRACER)` exceptions. Those exceptions exist only up to Yama **scope 1**. The lab tested
both values in one Protected Gaming Mode boot of the Fedora 45 prototype
([evidence](../evidence/M7/compat/ptrace-scope-wine-xproc-ab.txt), [performance.md](performance.md) finding F1):
- at scope 2, `WriteProcessMemory` on a child failed with `ERROR_ACCESS_DENIED`;
- after `sysctl kernel.yama.ptrace_scope=1` the same test passed;
- a non-descendant without the exception stayed blocked.

TGOS therefore measures `ptrace_scope=1`. Scope 2 would also break launchers, overlays and anti-cheat bootstrappers
that use those APIs. For the version after 0.1.10 a guard in the kernel applies scope 1's rule to root and to games in containers
([D-345](decisions.md#d-345)). What goes beyond that during play is the job of the anti-cheat's eBPF LSM program
([threat-model.md R4/R5](threat-model.md)).

### 3.2 What does *not* change

Steam, Proton, Vulkan and controllers should need nothing that §2 blocks. The out-of-tree drivers in the images, including
NVIDIA's open modules in the NVIDIA image, are **already signed with a well-known key** (Universal Blue), so they load
without a key of your own. That is why TGOS is based on Bazzite (D-002).

How far this was tested, on virtual hardware: Direct3D 9 to 12 test programs through Wine and VKD3D-Proton run in both
modes (E-040, TGOS 0.1.1, software rendering). On 0.1.7 they also run in both modes under real Proton in the Steam Linux
Runtime container (E-057, software rendering, [protected](../evidence/M7/proton-tgos-0.1.7/protected.txt),
[General](../evidence/M7/proton-tgos-0.1.7/general.txt), [performance.md §5](performance.md)). The kernel accepts the NVIDIA
driver's signature in protected mode (E-057, no GPU in the VM, [log](../evidence/M5/0.1.7/nvidia-open.txt)). The Steam client starts in protected mode and shows its sign-in window
(E-051, TGOS 0.1.4). On a real PC it was used signed in, and two games have run there with their
anti-cheat in this mode, none recorded for a whole match ([record](../evidence/physical/games-2026-12-11.md), E-065); see the
[game compatibility matrix](game-compatibility-matrix.md).
On the one physical PC a Radeon RX 9070 XT draws the desktop with acceleration (E-064, [record](../evidence/physical/first-start-2026-12-10.md)); no other real GPU has been tested.

### 3.3 Your own kernel parameters that make the verdict fail

(Since 0.1.9 the same is true of an initramfs built on the PC: `rpm-ostree initramfs --enable` and `initramfs-etc` make K-10
fail in Protected Gaming Mode, because only a published release's initrd passes, D-106. A disk that opens with the TPM,
`ujust setup-luks-tpm-unlock`, needs no such initramfs, and both go together: KI-135, D-269.)


Parameters you add with `rpm-ostree kargs` land on the protected entry too. Some that tuning guides recommend switch a
protection off, and `tgos status` then says `NOT_MET` **on purpose**. TGOS does not stop you from
using them. Examples:

| Group | Examples that fail the verdict |
|---|---|
| CPU security mitigations | `mitigations=off`, `nopti`, `spectre_v2=off`, `retbleed=off`, `ibt=off` |
| Memory protections | `nokaslr`, `norandmaps`, `init_on_alloc=0`, `hardened_usercopy=off`, `nosmap`, `vsyscall=emulate` |
| Hiding memory, also as a workaround for bad RAM | `memmap=…`, `mem=…` |
| IOMMU and interrupts | `intel_iommu=off`, `amd_iommu=off`, `iommu=pt`, `iommu=soft`, `iommu.strict=0`, `nointremap`, `noapic`, `nolapic`, `acpi=off` |
| Firmware and CPU microcode | `efi=noruntime`, `dis_ucode_ldr`, `microcode.amd_sha_check=off`, `clearcpuid=…` |
| Debugging and rescue shells | `init=…`, `rd.break`, `systemd.debug_shell`, `systemd.wants=debug-shell.service` (also `systemd.unit=`, `rd.systemd.wants=`, `rd.systemd.unit=` and the `breakpoint-*.service` units), `kgdboc=…`, `debugfs=on` |
| Skipping kernel start-up steps | `initcall_blacklist=…`, except for a short list of harmless names such as `simpledrm_platform_driver_init` |
| Controlling systemd (protected entry only) | `systemd.unit=…`, `systemd.mask=…`, `emergency`, `rescue`, `single` |

Ordinary options pass, for example `quiet`, `preempt=full`, `split_lock_detect=off`, `amdgpu.ppfeaturemask=…`,
`bluetooth.disable_ertm=1`. `selinux=0`, `enforcing=0` and `vfio-pci.ids=…` give a warning that does not count.

**How to remove one.** `sudo tgos status` names the parameter under K-6 or IO-1 and prints the command:

```sh
rpm-ostree kargs                                  # show the parameters, spelled as they must be deleted
sudo rpm-ostree kargs --delete='mitigations=off'  # remove one; the quotes matter if it contains a $ (memmap=)
systemctl reboot
```

Removing a parameter this way was tested on virtual hardware ([evidence](../evidence/M5/0.1.7/runtime-checks.txt), step c2).
The change creates a new deployment. The current one stays in the boot menu as the rollback entry, and an older one kept
for rollback may go. Do not delete the parameters of §1: neither a restart nor an update puts back one you removed. `ujust tgos-restore-parameters` does; it adds every parameter from
`/usr/lib/bootc/kargs.d/10-tgos-protected.toml` that is missing. It was tried by hand on an encrypted system that had lost `intel_iommu=on` **[VERIFIED, virtual]** (E-052, TGOS 0.1.5).

If you need such a parameter, keep it, but the machine then does not meet the requirements as TGOS judges them.
General mode does not help here: it never meets them.

Three more things that ordinary guides lead to:

- **A parameter that needs quotes**, such as the laptop workaround `acpi_osi="Windows 2020"`, fails MB-2 and K-6: a protected command line must not contain quotes, because the kernel, systemd and dracut read them
  differently. `tgos status` names it and prints the command that removes it, with the right quotes.
- **Network settings** (`sysctl.net.…`) belong in a file in `/etc/sysctl.d`, not on the kernel command line. There they make PM-2 fail, because TGOS's service that repeats the measured sysctls runs without access to the network.
- **`iommu=on`, `iommu=1` and `iommu=nopt`** from passthrough guides are accepted: they do nothing, or the same as TGOS's own `iommu.passthrough=0`. `iommu=pt` is not.

**What the rule is not.** K-6 is a reject list, not a list of allowed words: a parameter TGOS has not reviewed passes. The
complete rules are in [`src/tgos/policy/cmdline.py`](../src/tgos/policy/cmdline.py). To find gaps, the TGOS kernel was
booted once with each parameter it knows, on an emulated Intel and an emulated AMD IOMMU (DEVELOPMENT.md E-044). That test
used one parameter per boot, on virtual hardware, without EFI and without a TPM. K-6 also does not judge the parameters that
select the installed system (`ostree=` and similar; [threat-model.md R10](threat-model.md)).

---

## 4. Switching modes

Protected is the default; you only act to leave it.

- **In a terminal** **[VERIFIED, virtual]** (E-028):
  ```sh
  sudo tgos mode status              # which mode this boot is in, and what the next boot will be
  sudo tgos mode general --reboot    # restart into General (developer) mode, once
  sudo tgos mode protected --reboot  # restart into protected mode (any normal restart does the same)
  ```
  Without `--reboot` the choice applies to the next restart. `ujust tgos-mode general` and `ujust tgos-mode protected` run
  the commands with `--reboot`.
- **In the TGOS Security Dashboard** **[VERIFIED, virtual]** (E-051, TGOS 0.1.4): the restart buttons run the same commands after asking for an administrator
  password ([pictures](../evidence/M5/0.1.4/by-hand/README.md)).
- **In the boot menu** **[VERIFIED, virtual]** (E-051, TGOS 0.1.4): select the entry that ends in "General (developer) mode". The entry without that ending is
  Protected Gaming Mode. Since 0.1.5 the menu stays for five seconds; press an arrow key to stop the countdown. (Bazzite's own setting is one second. TGOS replaces
  only exactly that value, so a menu time or a hidden menu that you set yourself stays.)

General mode is always for one boot: the next start is protected again.

**There is one General entry per installed TGOS version** (deployment): `tgos-general-0` belongs to the default one,
`tgos-general-1` to the previous one. They are in `/boot/grub2/custom.cfg`, which TGOS updates at every boot and shutdown.
An entry is shown only while its kernel exists. If the default system is not TGOS, for example after you switched to stock
Bazzite, there are no General entries, and `tgos mode general` refuses. `sudo tgos bootentries status` shows the entries.
Since 0.1.8 the block ends with one entry that is not a system, `tgos-enroll-key`, the way back to the key screen
([install-and-recovery.md §7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing)).
`sudo tgos bootentries remove` deletes the TGOS block and leaves the rest of the file alone; a running TGOS writes it again
at the next shutdown or boot.

**No in-place switch.** Changing modes is always a reboot. PCR 8 must measure the new command line, and kexec is
disabled, so there is no way into a protected measurement without a fresh boot (see
[architecture.md §4.1](architecture.md)).

---

## 5. First-boot setup: enrolling the Universal Blue MOK

TGOS keeps Bazzite's kernel and modules, which Universal Blue signed (D-002). Secure Boot accepts them only after the
**Universal Blue key is enrolled as a Machine Owner Key (MOK), once**. The installer queues the key
([`image/installer/interactive.ks`](../image/installer/interactive.ks), password `universalblue`, the same as Bazzite's),
and you confirm it in MokManager at the first boot ([install-and-recovery.md §2](install-and-recovery.md)). If that question
was missed, the boot menu leads back to MokManager since 0.1.8
([install-and-recovery.md §7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing)).

The MOK list is measured into PCR 14. Every key in it must be well-known (SB-3); on a fresh TGOS installation these are
Fedora's and Universal Blue's. Any other key, for example a leftover local DKMS key, fails the verdict. Since 0.1.6 TGOS
checks its update images with two keys of its own (install-and-recovery.md §6). They are not Secure Boot keys: they are not
enrolled as MOKs and are not in the boot chain. A fresh 0.1.7 installation has the two MOKs above and no other
([log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)) **[VERIFIED, virtual]**.

---

## 6. Recovery if a protected boot fails

1. **Pick General mode in the boot menu** (§4). It carries none of the protected parameters, so a problem they cause (a
   buggy IOMMU firmware, for example) is absent there. Parameters you added yourself are still present. The installer writes the entry,
   so it is there from the very first start on (E-050, E-051).
2. **Go back to the previous version.** Select the previous deployment (`ostree:1`) in the boot menu for one boot. To stay on
   it: since 0.1.9 (E-170, **[UNTESTED]** on a PC), run `ujust tgos-updates back` there; it keeps that version
   and makes the daily update skip only the version you left (install-and-recovery.md §6). In 0.1.8 and older,
   run `ujust tgos-updates hold` in that version and restart: since 0.1.6 Bazzite's daily updater would otherwise install the
   newer version again, so `sudo bootc rollback` alone does not last (install-and-recovery.md §6). The same holds after the
   automatic way back of a version that failed its health check: hold the version that came back. Going back was tested on
   virtual hardware: with the boot menu (E-051, TGOS 0.1.4), and with `sudo bootc rollback` and the lab's own registry (E-052; from 0.1.7
   to 0.1.6: E-057, [log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)). `hold` was not part of these tests.
   Each version brings its own helper: a 0.1.6 started from the boot menu runs the helper of 0.1.6, with the known issues that
   are fixed in 0.1.7 (install-and-recovery.md §6 lists them and the ways around them on 0.1.6). Since 0.1.7 `hold` asks also in the
   newest version, because the restart would remove the previous one: answer no there if the newest version is the bad one
   (0.1.6 asks nothing there, and the restart removes the previous version). Since 0.1.7 the plain `ujust tgos-updates`, run
   in a version that you started from the boot menu and that already follows the tested versions, makes that version the next
   start if the next start would run a version from another address, for example after a developer build did not start
   properly. The plain helper of 0.1.6 does nothing there: run `hold`, answer yes, restart, then run `ujust tgos-updates`. If
   both versions follow `stable`, the plain helper changes nothing, in 0.1.7 too: use `hold`. The helper test of 0.1.7 shows
   this (scenarios newest, devplain, followmenu and sameimage), and also `hold` in a previous version started from the boot
   menu, the case of this step (scenario story): with the real bootc, ostree and rpm-ostree, but in containers with test
   images, not in a VM (E-057, [log](../evidence/M4/0.1.7/helper.txt)). Tried by hand on 0.1.6 in a VM, `hold` asked for the password and then
   ended with the registry's "unauthorized", because the packages on GitHub were still private; nothing changed (E-055,
   [record](../evidence/M5/0.1.6/by-hand/README.md)). In the same session the Bazzite Portal's "Rollback to the prior Bazzite
   deployment" and "Move to the stable update track" opened a terminal with TGOS's explanation; nothing was rebased, and the PC
   did not restart. Bazzite's updater app had no "Rollback Last Update" card and no Rebase page. Later on 2026-12-10 the packages
   were made public, and TGOS's tag `stable` was set to 0.1.6. Then a real update from GitHub's registry, 0.1.5 to 0.1.6, passed
   in a VM, with the commands given over ssh as root (E-056, 30 checks, [log](../evidence/M5/0.1.6/github-update.txt)). In that
   test `hold` made the PC follow `ghcr.io/mattgrass2001-bit/tgos:0.1.6` instead of `stable`. After a restart into that version
   and a `bootc rollback`, `hold` again made the running version the next start. `ujust tgos-updates` without `hold` ended the
   hold. That test did not run `hold` in an older version started from the boot menu, the case of this step.
   Afterwards `hold` and its end were tried by hand again in the desktop of the 0.1.6 VM above, now with the public packages.
   Each time the desktop's password window named the `bootc switch` command. After the password, `hold` queued
   `ghcr.io/mattgrass2001-bit/tgos:0.1.6` for the next start; `ujust tgos-updates` ended the hold and queued `stable` again
   (E-056, [record](../evidence/M5/0.1.6/by-hand-public/README.md); again automated input, no
   human tester). That VM had only 0.1.6, so this was not the case of this step either. Since 11:23 CST on 2026-12-10
   `stable` is 0.1.7. Then, in a VM, a 0.1.6 installed from its lab ISO found 0.1.7 on GitHub by itself: only its daily
   update service ran, with no `bootc switch` and no helper, and loaded 0.1.7 under the signature rule. After a restart 0.1.7
   ran, followed `stable`, and `tgos status` said met on a virtual TPM (E-059, 33 checks,
   [log](../evidence/M5/0.1.7/github-update.txt)). The lab started that service over ssh at once instead of waiting for its
   timer at 04:00. `hold` and its end worked there as in E-056; that test did not run `hold` in an older version started from
   the boot menu either. On the same VM the lab then ran `ujust tgos-updates nvidia`: the NVIDIA image of 0.1.7 came from
   GitHub, and `ujust tgos-updates desktop` brought the desktop image back (E-059, 17 checks,
   [log](../evidence/M5/0.1.7/github-nvidia.txt); no NVIDIA card in the VM). Not shown yet: a version taken
   back on GitHub, an NVIDIA GPU, `hold` by hand in 0.1.7, and going back or any other change of version on a physical PC (there the updater app and the daily update, started by its timer, have only found the version that already runs, E-064 and E-069, [record](../evidence/physical/first-start-2026-12-10.md)). If a parameter you just added is the cause, both
   entries are the same version: there `sudo bootc rollback` lasts, and `hold` is not needed.
3. **If Secure Boot refuses the kernel** (after a firmware reset, for example), enroll the Universal Blue key again. General
   mode does not help, because it uses the same kernel. The steps are in
   [install-and-recovery.md §7](install-and-recovery.md).

**If a new version fails its start-up health check at four starts, the previous version returns by itself** **[VERIFIED, virtual]** (E-052; with 0.1.7 as the new version: E-057, [log](../evidence/M5/0.1.7/fallback.txt)). This is greenboot, which Bazzite ships and
enables; TGOS adds no health check of its own. Up to 0.1.7 the daily update loads the failed version again the next day (KI-55); since 0.1.9 it no longer does ([D-036](decisions.md#d-036), UNIT). The checks that are active do not notice a black screen or a desktop that does not start: choose the previous version in the boot menu yourself then (step 2). In the lab a new version failed a health check on purpose at every start. It started four times, and then the
previous version came back without anybody doing anything: in Protected Gaming Mode, and attested. A version that hangs before the check cannot restart by itself.
Up to 0.1.8, after a first start that failed the check, each restart by hand counts as one of the four starts; a version whose
first start already hangs is never counted and starts again at every restart (KI-10, read in greenboot's source, E-177; the second
case was seen in VMs with 0.1.6 and 0.1.8, E-453, VIRTUAL; the first was not tested).
Since 0.1.9 (not for the update from 0.1.8, which runs 0.1.8's code) TGOS starts greenboot's count at the shutdown that writes the update into the boot menu, so a first start that hangs is
counted too, with four starts as before (E-224, [D-112](decisions.md#d-112), UNIT; seen in a lab VM with a first start that stops in the
emergency shell, E-204, VIRTUAL, [record](../evidence/fixes/count-starts/vm-e204/README.md); **[UNTESTED]** on a PC).
Also since 0.1.9, so that a version that ran well and then stops at every start is left too ([D-135](decisions.md#d-135),
[D-176](decisions.md#d-176), UNIT): once a start's check has passed, the same count begins for the running version, also when the
session then ends with a power cut. After four starts that stop before the check, the previous version returns and becomes the default. A kernel panic restarts the PC
after 30 s until the check has passed ([D-130](decisions.md#d-130), VIRTUAL), and after 10 s from then on, at most three times without a shutdown in between
([D-250](decisions.md#d-250), for the version after 0.1.10, VIRTUAL; not counted). A protected start
that cannot check or measure the system's files restarts too ([D-115](decisions.md#d-115), UNIT), so these starts are
counted.

**Lab/maintainer note:** the lab scripts answer the GRUB and MokManager menus through the serial console socket, e.g.
`printf '\033[A\r' | socat - UNIX-CONNECT:/srv/tgos-lab/vms/<vm>/run/serial.sock` (DEVELOPMENT.md E-012). Key presses for the virtual screen
(`lab/vm-display.py`) work as well; E-012 had found them ignored (E-051).

---

## 7. Maintainer checklist (per release)

`lab/release-build.sh` and `lab/release-test.sh` cover the first three points and the check that the shipped shim and GRUB
are listed, on virtual hardware. The Wine test, the parameter review and the revocation level are separate work.

- Confirm that `@LSM@` expanded to the kernel's real `CONFIG_LSM` with `bpf` present (K-5). On the Bazzite (OGC) kernel
  `CONFIG_LSM` lacks `lockdown`, but `SECURITY_LOCKDOWN_LSM_EARLY=y` keeps the lockdown LSM registered regardless
  ([research/R6 §F1.1](../research/R6-kernel-security.md)), so `lockdown=integrity` still takes effect.
- Verify that the protected entry passes every counted check (§1.2) via `tgos status` **and** remote
  `tgos attest --verifier-key <key>`. Expect `MET_ON_VIRTUAL_TPM` in the lab and `MET` on physical hardware.
- Confirm that General mode is marked `tgos.mode=general` and fails K-3, K-4 and IO-1 locally. Remotely K-2 fails as well
  and K-5 is unknown, because nothing measured proves there that module signatures are enforced or that the
  BPF LSM is requested ([suite report](../evidence/M6/tgos-dev-0.1.7/security-report.md), N-05).
- Re-run the Wine cross-process memory test (bench `security` area) when Proton or the kernel's Yama changes (§3.1).
- A new kernel needs a new review of its parameters (K-6; DEVELOPMENT.md E-044).
- Keep SbatLevel/dbx current (SB-4) so revoked shim/GRUB generations are rejected. List a new GRUB or shim build in
  [`data/reference/`](../data/reference) before a release ships it; an unlisted build fails MB-2 and K-1.
  When a distribution publishes a GRUB security fix, list the fixed build and mark the older listed builds with
  `tools/refvalues.py grub-lacks-fixes`; SB-5 then names what they lack ([D-183](decisions.md#d-183)).

### Exit codes

| Code | `tgos status` | `tgos attest` | `tgos verify-result` |
|---|---|---|---|
| 0 | met | met | signature valid for the pinned key, result within its lifetime, every `--challenge`/`--expect-ak-name`/`--expect-ek-pseudonym` matches ; the output ends with the signed verdict and `hardware_trust` (0.1.8), and 0 does not mean `met` unless `--require-met` was given (since 0.1.9, with `--require-pass CHECK`; [D-128](decisions.md#d-128)) |
| 1 | not met | not met | signature invalid, result expired or without a valid expiry time, a mismatch, or (since 0.1.9) a `--require-met`, `--require-pass`, `--require-min-release` or `--require-baseline` not met (for 0.9 the first and the last also need a key that the TPM certified, [D-365](decisions.md#d-365)) |
| 2 | wrong command line | error or refusal: verifier unreachable or refusing, plain http not allowed, malformed answer (since 0.1.8 also one that cannot be shown, such as a missing or non-text field, a key twice, nesting too deep or an unpaired surrogate), wrong pinned key (also one in another base64 spelling), and any unexpected error (a traceback would exit 1, which means "not met") | file or `--challenge` unreadable (since 0.1.8 also a file with a key twice in an object, nesting too deep or an unpaired surrogate; since 0.1.9 also an empty `--challenge`, `--expect-ak-name` or `--expect-ek-pseudonym`, which was skipped before, KI-137, and a `--require-pass` value that is not one check's id) |
| 3 | met, but only on a virtual TPM; in the version after 0.1.10 also in a virtual machine that uses a real one ([D-355](decisions.md#d-355)) | the same | - |
| 4 | not run as root | - | - |
| 5 | - | result **not authenticated** (no verifier key pinned), whatever verdict it carries | no verifier key pinned |

`tgos mode` and `tgos bootentries`: 0 done; 1 failed or refused, and for `tgos bootentries status` also "not up to date";
since 0.1.8 `tgos bootentries status` returns 1 also when `TGOS-KERNEL-KEY.cer` on the EFI partition is missing, different
from the image's certificate or not a regular file (a PC without an EFI partition, or a user who cannot read it, does not
count; UNIT, [record](../evidence/fixes/real-pc/menu/FIXES.md)); 2 not run as root, or wrong command line. The two `status` actions do not need root, but may then be unable to read the boot
files (`tgos bootentries status` then returns 1).
