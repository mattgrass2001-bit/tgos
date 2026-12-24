# E-387: the kernel's helpers for virtual machines are not for every program

2026-12-22, [D-260](../../../docs/decisions.md#d-260), [KI-214](../../../docs/known-issues.md), for the version after 0.1.10. **Seen:** VIRTUAL (16 of 16 checks in a VM), UNIT for the build's checks. **With real virtual machines on a PC: [UNTESTED].**

## What was open

Two parts of the kernel that only virtual machines need were in reach of every program, on every PC, in both modes:

- **Sockets between a PC and its virtual machines** (`AF_VSOCK`, "vsock"). A program that asks for one makes the kernel load the driver, and through `vsock_loopback` the PC talks to itself, so no virtual machine is needed. The kernel project's list has 50 records for `net/vmw_vsock`, 28 of them of 2026.
  Researchers have become root from an ordinary account through it with [CVE-2024-50264](https://swarm.ptsecurity.com/?p=6406), CVE-2025-21756 and [CVE-2026-53365](https://tuxcare.com/pt-br/blog/cve-vsockdrop/) (this page is in Portuguese). For the last one a program is public; it goes through `io_uring`, which TGOS leaves to root as well
  ([D-222](../../../docs/decisions.md#d-222)).
- **`/dev/vhost-net` and `/dev/vhost-vsock`**, with which the kernel does a virtual machine's network and sockets by itself. systemd's rule gives both to every program (mode 0666 in Fedora), and opening one loads its driver. The same list has 10 records of 2025 and 2026 for the code behind these two (`net.c`, `vsock.c` and `vhost.c` in
  `drivers/vhost`; 25 more are about other files there).

The kernels of 0.1.8, 0.1.9 (7.3.6) and 0.1.10 (7.3.9) have the three flaws above repaired, by the version numbers of the fixes (Linux 7.1 and before). Five others in the sockets were repaired between 7.3.6 and 7.3.9 ([list](../closed-modules/flaws-7.3.6-to-7.3.9.txt)); by their descriptions they concern Hyper-V, VMware, a wake from
sleep that fails, and sockets that a BPF program of root redirects. **Two are still open in 7.3.9** and repaired in 7.3.10: CVE-2026-157667 and CVE-2026-157357. By its description the first needs two kinds of these sockets on one PC, for example the one of `vsock_loopback` and the one of `/dev/vhost-vsock`; what a program gains by it was not looked into. The second lets a reader wait too long.

So this closes the way to one flaw that 0.1.10's kernel has, and the way to the next ones of their kind.

## What it is now

- `/usr/lib/modprobe.d/tgos-closed-vm-sockets.conf` names `vsock_loopback`, `vmw_vsock_vmci_transport` (VMware), `hv_sock` (Hyper-V) and `vsock_diag` (the list that `ss --vsock` shows). No program makes the kernel load them. `image/build/modules-check.py` stops a build in which another name brings one back.
- `/usr/lib/udev/rules.d/72-tgos-vm-devices.rules`: mode 0660 and group `kvm` for both devices, before and after their drivers are loaded.
- `/usr/lib/tmpfiles.d/zz-tgos-vm-devices.conf` says the same to systemd-tmpfiles, which would otherwise give them to every program again whenever root runs it. The `zz` matters: for two lines of the type `z` with one path, systemd-tmpfiles 262 does both in the order of the files' names, although its manual says that the first one counts.
- `image/build/udev-check.py` stops a build in which any rule or line gives one of the two to anybody else, or TGOS's own is missing or hidden. `build.sh` then has the base's own systemd-tmpfiles set the rights of two files with these names, and stops when they are not TGOS's.
- `/dev/kvm` stays open to every program. GNOME Boxes, quickemu and Android's emulator use it without root.

## Who needs it

The base has neither QEMU for PCs nor libvirt. Its programs and libraries, searched for the names of the devices and of the sockets:

| Program | What it does with them | Now |
|---|---|---|
| `libopenconnect` | asks for `/dev/vhost-net` to move packets faster | A VPN of the kind OpenConnect (Cisco AnyConnect, GlobalProtect and others) that the desktop starts runs as the user `nm-openconnect`. It says "Failed to open /dev/vhost-net" in the log and goes on without, as on kernels without the driver. The VPN may be slower at high rates. `sudo openconnect` still gets it |
| `systemd-vmspawn` (needs a QEMU that the PC's owner adds) | opens `/dev/vhost-vsock` for the virtual machine that it starts | without root the machine starts without the socket (`vmspawn-util.c`), so vmspawn does not hear when it is up, nor its exit status, and offers no SSH through it |
| systemd itself (`kmod-setup.c`) | loads the sockets at the start of a PC that is a virtual machine with virtio devices | keeps the one for the device (`vmw_vsock_virtio_transport`); `vsock_loopback` stays out |
| `systemd-ssh-proxy`, `p11-kit`, `podman`, `libfreerdp`, `qemu-ga`, `hostnamectl` and others | can use such a socket when somebody names one | nothing changes unless somebody does |

Not in the base, but common. Read in the programs' sources, at their current state, and not tried:

| Program | Now |
|---|---|
| GNOME Boxes, quickemu, and virt-manager as `ujust setup-virtualization` installs it (a Flatpak whose machines run as the person) | nothing changes with their usual network (user mode), which uses neither device |
| A virtual machine without root on a network bridge through QEMU's helper (`-nic bridge`) | works, with a slower network |
| QEMU by hand with `vhost=on`, and a virtual machine of libvirt that runs as the person and has a `<vsock>` device or asks for `vhost` by name | does not start, until its owner is in the group `kvm` |
| Windows in a container (WinBoat, dockur/windows) in rootless Podman | goes on without `vhost-net`, with a slower network |
| Claude Desktop's Cowork, `mkosi` | the first needs `/dev/vhost-vsock`, so the group `kvm`; the second goes on without |
| libvirt that an owner adds to the system | nothing changes: it runs as root, opens the devices and hands them to the virtual machine |
| VMware Workstation, and TGOS as a guest of VMware or Hyper-V | the sockets between the PC and the machine are missing. Neither was tried here |

**The way back.** An empty file `/etc/modprobe.d/tgos-closed-vm-sockets.conf` for the sockets, and since D-341 also their names in `/etc/modules-load.d/vsock.conf` ([below](#the-way-back-once-more-e-739)). For the devices the PC's owner joins the group `kvm`. On this system `usermod` alone does nothing and says nothing, because the group stands in `/usr/lib/group` only; its line has to be copied to `/etc/group` first. [The help page](../../../docs/when-something-goes-wrong.md)
has the commands, and the VM case runs exactly those.

**What it does not do.** Once `vhost_vsock` is loaded, because a virtual machine got such a socket, every program can open one again until the PC restarts: the kernel has no right for that, and nothing unloads the driver. On a TGOS PC that is a virtual machine itself this holds all the time.

## In a VM

The case `what-programs-get-of-virtual-machines` ([lab/edge-cases.py](../../../lab/edge-cases.py)) on GitHub's machines, 2026-12-22, VIRTUAL. The lab's PC is a virtual machine, for which systemd loads some of these modules at the start. The case takes them out first, so that the kernel stands as on a PC that is none.

| The PC | A program asks for a socket, and opens the two devices | The kernel loads for it | Checks |
|---|---|---|---|
| [A build of this branch](vm/new-base.txt) | the socket is not supported, both devices are refused, also after `systemd-tmpfiles` ran once more | nothing | 16 of 16 passed |
| The same, after the help page's commands for the group `kvm` and with the empty file | the PC's owner gets all three; a program without the group gets the socket and neither device | the drivers of both | (in the 16) |
| The same, after the commands that take it back | as at first | nothing | (in the 16) |
| [0.1.8](vm/0.1.8.txt) | all three | eight modules, among them `vhost_net`, `vhost_vsock` and `vsock_loopback` | 10 of the 16 failed |

`/dev/kvm` was open to every program in all of them, as intended. In the last line of each output root opens `/dev/vhost-vsock`, as for a virtual machine with a socket, and a program gets a socket from then on, as said under "What it does not do".

### The way back once more (E-739)

On 2026-12-23 the guards in the kernel became stricter ([D-341](../../../docs/decisions.md#d-341)): a program without root no longer gets a kind of socket that the kernel does not have yet. That is a second door behind the one of this page, and the owner's empty file opens only the first. The help page still said that the file is enough.
The case ran again on the published developer build `dev-g8096f33` on 2026-12-24 and failed at this one check ([output](vm/the-way-back-before-e-739.txt)): `with the owner's empty file a program gets a socket: OSError: [Errno 97] Address family not supported by protocol`. On a PC it would have been the same, because a PC has nothing that loads the sockets at the start. No protection
was missing. No released version has the guard.

Now the help page has a second command: the names of the modules go into `/etc/modules-load.d/vsock.conf`, and the start loads them. By reading, the list of closed protocols had the same gap for SCTP and other kinds of sockets and of network devices (not for the protocols of cars, which the guard lets through), and its text says the same now. The case runs the commands for the sockets of virtual machines and for SCTP. In a VM with this change over the developer build of the day, 2026-12-24, all 20
checks passed ([output](vm/the-way-back.txt)): with the first file alone the guard still refuses SCTP, with both the start loads the modules, a program without root gets both kinds of sockets, and after the files are gone all is closed again. The wording of two checks, and one more check that names the module that
only the second file asks for, came after that run; its output shows that module as loaded at the start.

## The independent review

An independent reviewer checked the change on 2026-12-22. It ran the base's own programs (systemd 262.2, `usermod`, `modprobe`) over the unpacked base, and planted faults in a copy. What it found, and what changed:

- The new step in `build.sh` stopped every build: `udevadm cat` has no option `--no-pager`. The test's stand-in accepted the option, so the test passed. The first VM of this change failed at that line as well. The step now runs one program for real, and its stand-in refuses what the program does not know.
- TGOS's file for systemd-tmpfiles was called `60-tgos-vm-devices.conf` and had no lasting effect: the base's line came after it. It comes last now ([the base's programs with both names](on-the-base.txt)).
- The advice to owners did nothing, as said above.
- The build's check saw only one of twelve ways in which a later base could undo the rule. `udev-check.py`, which already follows patterns, groups, access lists and programs, does it now, and all twelve are in `tests/test_vm_devices.py`.
- The record left out the VPN, libvirt without root, WinBoat and others, called virt-manager a service of root, and said that no open flaw is known, while the kernel project's list has two.
- The VM case tried the group by its number and not by the commands that owners are told, and five faults planted in it went unnoticed. Its stand-in has all of them now.
