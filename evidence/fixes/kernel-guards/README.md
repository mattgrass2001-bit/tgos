# Parts of the kernel that no game needs are for root only (E-542, D-264, KI-313; E-661, D-341, KI-380)

2026-12-23, for the version after 0.1.10. It goes on from [Android's driver](../android-driver/README.md) (E-383).

## What was found

Fedora's kernel has these parts built in. They are no modules, so the lists of closed modules do not reach them, and the kernel has no setting that leaves them to root. The numbers come from the kernel project's own records of flaws (CVE) of 2026, counted by the files that each record names; "still open" are those that the records call repaired only after 7.3.9, the kernel of 0.1.10 (`tools/kernel-flaws.py`).

| Part | Who reaches it | Flaws of 2026 | Still open in 7.3.9 | Who needs it |
|---|---|---|---|---|
| Performance counters (`perf_event_open`) | every program | 54 | 12 | profilers, `rr`, Tracy; Plasma's display of an Intel graphics card, which has the right to them |
| The kernel's encryption service (`AF_ALG`) | every program | about 12 | 0 | Bluetooth's service and `cryptsetup benchmark`, as root; one engine of OpenSSL that nothing switches on |
| TCP over several networks at once (MPTCP) | every program | 50 | 7 | `curl --mptcp`, which fails without it; programs in Go ask for it when they listen, and take TCP without it |
| Packets by hand (`AF_PACKET`, `AF_XDP`) | every program, in a user namespace of its own | 19 and 18 | 1 and 1 | DHCP clients and `tcpdump` inside containers with a user namespace of their own |
| Traffic control (`tc`) | the same | 119 | 1 | `tc` inside such containers |
| The firewall's rules (nftables) | the same | 200 | 2 | networks that podman and Docker make without root |

Later on the same day the rest of the network was read in the same way (E-661). These parts are reached from a user namespace too. Some are modules, which the kernel loads when such a program asks for them. "Still open" here counts only the flaws that a program without root reaches in 7.3.9, by [reading each one](../kernel-flaws-7.3.9/README.md):

| Part | Flaws of 2026 | Still open in 7.3.9 and reached | Who needs it |
|---|---|---|---|
| IPsec's settings (`xfrm`, `af_key`) | 79 | 0 | VPNs, as root |
| Old tunnels (`sit`, `gre`, `ipip`, `ip6_tunnel`, `ip_vti`) | 37 | 0 | VPNs and IPv6 through a provider, as root |
| Tunnels that hang on routes (segment routing, IOAM, RPL) | 26 | 2 | networks of providers |
| The queue that hands packets to a program (NFQUEUE) | 11 | 1 | OpenSnitch, zapret, Suricata, as root |
| Shared next hops | 7 | 0 | routers |
| Virtual routers (`vrf`) | not counted | 1 | routers |

None of these flaws was tried, and nothing here says how one is used.

## What was done

`tgos-kernel-guards` replaces `tgos-android-driver`. It puts six small programs into the kernel (BPF LSM) before `systemd-logind`, at the places where the kernel asks its security modules: a new mount, a performance counter, a new socket, a message to the network's administration, and (E-661) the loading of a module and an option of a socket. Each says no to what stands in the table and lets everything else go on. A no of another security module stands.

- **Counters:** closed without `CAP_PERFMON` on the PC itself.
- **Encryption service:** closed in every user namespace and without root. The answer is "no such family", as from a kernel without it.
- **MPTCP:** closed for everybody, and for the listener that the kernel itself opens when a program sets up an address for it in a network of its own. The answer is "no such protocol".
- **Packets by hand, traffic control:** closed where the network belongs to a user namespace. The guard reads every message of a piece, however many there are (before E-661: up to 128, and more were refused), and refuses a piece that it cannot read. Questions about traffic control are answered as before.
- **The firewall's rules (nftables):** the same, in Protected Gaming Mode only.
- **IPsec's settings, those for one socket too (four options of `setsockopt`), NFQUEUE, changes of shared next hops, and routes with a tunnel** (E-661): closed where the network belongs to a user namespace. A route with a tunnel can neither be made nor taken away, also when it is one of several ways of a route. Other routes go on. All of this is the part `network-tools`, as packets by hand are.
- **Kinds of sockets and network devices that the kernel does not have yet** (E-661): not loaded for a program without root, except those that programs and containers use: Bluetooth, what the firewall is spoken to with, the administration of Wi-Fi and WireGuard, and the devices `veth`, `bridge`, `vlan`, `macvlan`, `macvtap`, `ipvlan`, `ipvtap`, `vxlan`, `wireguard`, `dummy` and `netkit`. That stops
  `sit`, `gre`, PPP, `vrf`, `team`, `ifb`, InfiniBand and others, and the module behind NFQUEUE. The lists of sockets that `ss` shows are built into this kernel and need no loading.

Each part is opened by an empty file `/etc/tgos/programs-may-use-NAME` and a restart of the service. If one guard cannot be put in, the others are, and the unit stands as failed with the reason. A guard from an earlier run stays until the new one is in its place. When the kernel was started without BPF (`lsm=`), it would take the guards and never ask them; the program looks for that first and says that no guard is in. The build stops at a kernel without BPF's part for this, and since E-926 also at one that a single guard does not fit ([record](../names-in-the-base/README.md)).

## Seen

| What | Level | How |
|---|---|---|
| The instructions of each guard in a small model of the kernel's machine; the places in the kernel's structures, read from made-up descriptions of its types; how `lab/small-kernel-vm.py` judges what a VM says | UNIT | `tests/test_kernel_guards.py` |
| The real kernel of 0.1.10, with its real description of its types, and with nothing but Python: 774 answers in each of the two modes, all as expected ([output](small-vm.txt); 389 in the first form of E-542). Four kinds of programs (one without root, the same in a user namespace, root, root in a user namespace) ask for each part before the guards, with them, with everything opened, with only the network tools open, and with all closed again. Ordinary TCP, UDP, local sockets, questions about the network and what Flatpak's sandbox does with its own network go on. A third VM starts with an `lsm=` that leaves BPF out: nothing is closed, and the program says so | VIRTUAL | `lab/small-kernel-vm.py`, about a minute, without KVM too |
| A whole PC with the image of E-542 | VIRTUAL: 18 of 18 checks with a developer build ([output](vm/this-build.txt)), and 8 of 8 for Android's driver, whose guard this program now puts in ([output](vm/android-this-build.txt)). The published 0.1.9 fails 6 of the 18 ([output](vm/published-0.1.9.txt)). A container on a network that podman made is refused in Protected Gaming Mode and works in General Mode | the VM cases `kernel-parts-that-no-game-needs` and `androids-driver-and-programs` |
| podman's helper `pasta` on a PC with two routers, whose route has several ways: it works with the guards in both modes ([output](two-routers.txt)) | VIRTUAL | the same kernel with the base's `ip` and `pasta`, in a small VM |
| A whole PC with the final form of E-661, from this change's own files over the newest developer build | VIRTUAL: 27 of 27 checks ([output](vm/e661-this-build.txt)), 8 of 8 for Android's driver ([output](vm/e661-android-this-build.txt)) and 14 of 14 for the networks that people use, WireGuard, a hotspot, Waydroid's network and containers among them ([output](vm/e661-networks-this-build.txt)). The developer build of the same day, which has only the guards of E-542, fails 6 of 25 ([output](vm/e661-build-before.txt)): five because the new parts answer there; the sixth was a fault of the case, which took a line about another program for one about the guards, and is repaired | the VM cases `kernel-parts-that-no-game-needs`, `androids-driver-and-programs` and `networks-that-people-use` on GitHub's machines |

How long the guards may read was the hard part of E-661. The kernel proves that a guard ends before it takes it, by following each way through it. With a counter it gave up at about 60 rounds. The guard now asks the kernel in each round whether it may go on (`may_goto`, Linux 6.9 and later), and where it may not, it says no. The kernel followed 447 instructions for it (162 are there), 449 for the loading of modules (230 are there), and 75 for the options of a socket (31 are there); a million is the limit.

Three settings that look like a simpler way were tried in small VMs with the same kernel and do not do it: `kernel.perf_event_paranoid=4` changed nothing; with `net.mptcp.enabled=0` a program in a network of its own had MPTCP again; `crypto.af_alg_restrict=2` refused the encryption service to root as well.

Not shown: Waydroid, a VPN client in a container, and a real PC. No game was run with the guards; that no game needs these parts is by reading what they are for and by what Wine and Proton use.

## What stays open

- In General Mode the firewall's rules in a user namespace, because podman's own networks need them.
- The older interface of iptables in a user namespace, in Protected Gaming Mode too, once root has loaded the module `ip_tables`. It does not go through the sockets that the guard looks at. Nothing was found in the image that loads the module by itself.
- The messages that set up MPTCP in a network of a program's own. Without its sockets they have nothing to work on, but the kernel still reads them.
- A module that root has loaded, for a VPN for example, is there for programs in networks of their own too: the kernel does not ask for it a second time. In the VM `qrtr`, which modems and new Wi-Fi cards use, was there from the start for this reason.
- A part that is opened is open to all programs.
- Root can take the guards out (`/sys/fs/bpf/tgos-guard-*`). They hold back programs without root, not root. They are not measured.
- The parts of the kernel that programs must reach: the graphics drivers, the network's common code, file systems.

## Review

An independent review read the change, ran the real kernel in small VMs with questions of its own, and planted 35 faults. It confirmed the hooks, the instructions, the numbers and the order at the start, and all 382 answers of the first form. What it found, and what changed:

- **The program said "closed" when the kernel had been started with an `lsm=` without BPF.** The kernel takes the guards then and never asks them. The program checks it now and fails.
- **MPTCP was not closed for everybody:** a program that is administrator of its own network could have the kernel open a listener for it. That is closed; the messages themselves still reach the kernel (above).
- **A failed restart could leave no guard at all.** The new guard takes the place of the old one in one step now, and a failure leaves the old one in.
- `curl --mptcp` does not take plain TCP; the encryption service does have a setting; the older interface of iptables stays open; containers that root starts with a user namespace, and Docker without root, are affected too. The texts said otherwise or nothing.
- 10 of its 35 faults went unnoticed, most of them in the lab's own judgment. Tests were added. Afterward 26 faults were planted, those 10 or their like among them; three went unnoticed at first, and all are noticed now.

A second review read the change of E-661, also in small VMs with the real kernel. What it found, and what changed:

- **A PC with two routers would have lost podman's network.** The first form refused every route with several ways, because one of them can hold a tunnel. `pasta` copies such a route from the PC and gave up. The guard now reads each way.
- **A route with a tunnel could still be taken away,** and the kernel sets the tunnel up from the program's own words before it looks for the route. That is refused now as the making is.
- **A program could still have the kernel load the part for NFQUEUE,** though not use it. That is closed.
- The record named one kind of socket too many as still loaded, and an old number.
- **IPsec's rules can also be given to a single socket, as an option of it.** The guard for sockets does not see that. A sixth guard refuses it where the socket's network belongs to a user namespace.

Afterward 108 faults were planted in the guards, in K-15 and in the tools for a new base, one at a time. 103 are noticed by the tests; the other five change nothing that anybody could see.
