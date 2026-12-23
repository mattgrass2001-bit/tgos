# Parts of the kernel that no game needs are for root only (E-542; D-264; KI-313)

2026-12-23, for the version after 0.1.10. It goes on from [Android's driver](../android-driver/README.md) (E-383).

## What was found

Fedora's kernel has these parts built in. They are no modules, so the lists of closed modules do not reach them, and the kernel has no switch that leaves them to root. The numbers come from the kernel project's own records of flaws (CVE) of 2026, counted by the files that each record names; "still open" are those that the records call repaired only after 7.3.9, the kernel of 0.1.10 (`tools/kernel-flaws.py`).

| Part | Who reaches it | Flaws of 2026 | Still open in 7.3.9 | Who needs it |
|---|---|---|---|---|
| Performance counters (`perf_event_open`) | every program | 54 | 12 | profilers, `rr`, Tracy; Plasma's display of an Intel graphics card, which has the right to them |
| The kernel's encryption service (`AF_ALG`) | every program | about 12 | 0 | Bluetooth's service and `cryptsetup benchmark`, as root; one engine of OpenSSL that nothing switches on |
| TCP over several networks at once (MPTCP) | every program | 50 | 7 | `curl --mptcp`; programs in Go ask for it when they listen, and take TCP without it |
| Packets by hand (`AF_PACKET`, `AF_XDP`) | every program, in a user namespace of its own | 19 and 18 | 1 and 1 | DHCP clients and `tcpdump` inside containers without root |
| Traffic control (`tc`) | the same | 119 | 1 | `tc` inside containers without root |
| The firewall's rules (nftables) | the same | 200 | 2 | networks that podman makes without root |

None of these flaws was tried, and nothing here says how one is used.

## What was done

`tgos-kernel-guards` replaces `tgos-android-driver`. It puts four small programs into the kernel (BPF LSM) before `systemd-logind`, at the places where the kernel asks its security modules: a new mount, a performance counter, a new socket, a message to the network's administration. Each says no to what stands in the table and lets everything else go on. A no of another security module stands.

- **Counters:** closed without `CAP_PERFMON` on the PC itself.
- **Encryption service:** closed in every user namespace and without root. The answer is "no such family", as from a kernel without it.
- **MPTCP:** closed for everybody. The answer is "no such protocol", at which programs take TCP.
- **Packets by hand, traffic control:** closed where the network belongs to a user namespace. The guard reads up to 100 messages of one piece and refuses a piece that it cannot read to its end. Questions about traffic control are answered as before.
- **The firewall's rules:** the same, in Protected Gaming Mode only.

Each part is opened by an empty file `/etc/tgos/programs-may-use-NAME` and a restart of the service. If one guard cannot be put in, the others are, and the unit stands as failed with the reason. The build stops at a kernel that lacks what they need.

## Seen

| What | Level | How |
|---|---|---|
| The instructions of each guard in a small model of the kernel's machine; the places in the kernel's structures, read from the base's real description of its types and from made-up ones | UNIT | `tests/test_kernel_guards.py` |
| The real kernel of 0.1.10 with nothing but Python: 382 answers in each of the two modes, all as expected ([output](small-vm.txt)). Four kinds of programs (one without root, the same in a user namespace, root, root in a user namespace) ask for each part before the guards, with them, with everything opened, with only the network tools open, and with all closed again. Ordinary TCP, UDP, local sockets, questions about the network and what Flatpak's sandbox does with its own network go on | VIRTUAL | `lab/small-kernel-vm.py`, about a minute, without KVM too |
| A whole PC with the image of this branch | @@SEEN542@@ | the VM cases `kernel-parts-that-no-game-needs` and `androids-driver-and-programs` |

Two settings that look like a simpler way were tried in the same small VM and do not do it: `kernel.perf_event_paranoid=4` changed nothing, and with `net.mptcp.enabled=0` a program in a network of its own had MPTCP again.

Not shown: Waydroid, a VPN client in a container, and a real PC. No game was run with the guards; that no game needs these parts is by reading what they are for and by what Wine and Proton use.

## What stays open

- In General Mode the firewall's rules in a user namespace, because podman's own networks need them.
- A part that the owner opens is open to all programs.
- Root can take the guards out (`/sys/fs/bpf/tgos-guard-*`). They hold back programs without root, not root. They are not measured.
- The parts of the kernel that programs must reach: the graphics drivers, the network's common code, file systems.

## Review

@@REVIEW542@@
