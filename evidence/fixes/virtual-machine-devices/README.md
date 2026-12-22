# E-387: the kernel's helpers for virtual machines are not for every program

2026-12-22, [D-260](../../../docs/decisions.md#d-260), [KI-214](../../../docs/known-issues.md), for the version after 0.1.10. **Seen:** @@LEVEL260@@. **With real virtual machines on a PC: [UNTESTED].**

## What was open

Two parts of the kernel that only virtual machines need were in reach of every program, on every PC, in both modes:

- **Sockets between a PC and its virtual machines** (`AF_VSOCK`, "vsock"). A program that asks for one makes the kernel load the driver, and through `vsock_loopback` the PC talks to itself, so no virtual machine is needed. The kernel project's list has 50 records for `net/vmw_vsock`, 28 of them of 2026.
  Researchers have become root from an ordinary account through it with [CVE-2024-50264](https://swarm.ptsecurity.com/?p=6406), CVE-2025-21756 and [CVE-2026-53365](https://tuxcare.com/pt-br/blog/cve-vsockdrop/). For the last one a program is public.
- **`/dev/vhost-net` and `/dev/vhost-vsock`**, with which the kernel does a virtual machine's network and sockets by itself. systemd's rule gives both to every program (mode 0666 in Fedora), and opening one loads its driver. The same list has 35 records for `drivers/vhost` in 2025 and 2026.

The kernels of 0.1.8, 0.1.9 (7.3.6) and 0.1.10 (7.3.9) have these three repaired, by the version numbers of the fixes (Linux 7.1 and before). Five other flaws in the sockets were repaired between 7.3.6 and 7.3.9 ([list](../closed-modules/flaws-7.3.6-to-7.3.9.txt)); by their descriptions they concern Hyper-V, VMware, a wake from sleep that fails, and sockets that a BPF program of root redirects. So this closes no hole that is known here in 0.1.10.
It takes the next one of its kind out of reach.

## What it is now

- `/usr/lib/modprobe.d/tgos-closed-vm-sockets.conf` names `vsock_loopback`, `vmw_vsock_vmci_transport` (VMware), `hv_sock` (Hyper-V) and `vsock_diag` (the list that `ss --vsock` shows). No program makes the kernel load them. `image/build/modules-check.py` stops a build in which another name brings one back.
- `/usr/lib/udev/rules.d/72-tgos-vm-devices.rules` and `/usr/lib/tmpfiles.d/60-tgos-vm-devices.conf`: mode 0660 and group `kvm` for both devices, before and after their drivers are loaded. Both files are needed: systemd-tmpfiles makes the devices early in the start, and udev sets them again when a driver comes. `build.sh` asks
  both programs for their own reading of all files and stops when a later base wins.
- `/dev/kvm` stays open to every program. GNOME Boxes, quickemu and Android's emulator use it without root.

## Who needs it

The base's programs and libraries, searched for the names of the devices and of the sockets:

| Program | What it does with them | Now |
|---|---|---|
| `systemd-vmspawn` | opens `/dev/vhost-vsock` for a virtual machine that somebody starts by hand | without root the machine starts without the socket (`vmspawn-util.c`: "Permission denied ... Not adding a vsock device"), so systemd does not hear from it when it is up |
| `libopenconnect` | asks for `/dev/vhost-net` to move packets faster | NetworkManager's VPN helper and `sudo openconnect` run with root's rights and still get it; the library goes on without |
| systemd itself (`kmod-setup.c`) | loads the sockets at the start of a PC that is a virtual machine with virtio devices | keeps the one for the device (`vmw_vsock_virtio_transport`); `vsock_loopback` stays out |
| `systemd-ssh-proxy`, `p11-kit`, `podman`, `libfreerdp`, `qemu-ga`, `hostnamectl` and others | can use such a socket when somebody names one | nothing changes unless somebody does |

Not in the base, but common:

| Program | Now |
|---|---|
| virt-manager and `libvirt` as `ujust setup-virtualization` sets them up | nothing changes: `libvirtd` runs as root, opens the devices and hands them to the virtual machine |
| QEMU, quickemu and GNOME Boxes without root | nothing changes with their usual network (user mode), which has no use for `vhost-net`. With a bridge the network works without the kernel's help and is slower |
| VMware Workstation, and TGOS as a guest of VMware or Hyper-V | the sockets between the PC and the machine are missing. Neither was tried here |

The way back is one command each: `sudo usermod -aG kvm NAME` for the devices, an empty file `/etc/modprobe.d/tgos-closed-vm-sockets.conf` for the sockets.

**What it does not do.** While a virtual machine with a socket runs (`vhost_vsock` is loaded then), every program can open such a socket again, because the kernel has no right for that. On a TGOS PC that is a virtual machine itself, this holds all the time.

## In a VM

@@VM387@@

## The independent review

@@REVIEW387@@
