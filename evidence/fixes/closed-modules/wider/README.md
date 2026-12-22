# The wider list: 89 modules that programs no longer bring into the kernel (E-480, D-221)

2026-12-22, for the version after 0.1.9. [E-478](../README.md) closed eight modules in a hurry, because one of them had a flaw with a public program. This page asks the question
behind it: which other modules can a program without root bring into the kernel, although no game, no service of the image and no ordinary use of a gaming PC needs them?

## What a program can ask for

`modules-check.py` reads the kernel's own index. In the base with kernel 7.3.9 a program can ask for 493 modules by an alias. [tools/surface.py](../tools/surface.py) counts for each how
many records the kernel project published for its source files: 11,679 records of 2026 and 2,667 of 2025, from the clone of its repository `vulns` that E-478 used
([list](flaws-by-module.txt)). A record is a flaw that was fixed, not one that is open, and most need something that a program does not have. The number says where flaws are found.

The 89 closed modules had 548 records in 2026 and 121 in 2025. SCTP, `batman_adv`, RxRPC, TIPC, SMC, RDS, `ip_vs`, AFS, Open vSwitch, `tls` and `bonding` are the first eleven.

## What stays open, and why

| Module | Records 2026 / 2025 | Why it stays |
|---|---|---|
| `bluetooth`, `rfcomm`, `cfg80211`, `fuse`, `overlay`, `bridge`, `veth`, `tun`, `nf_tables`, `nf_conntrack`, `ppp_generic` | 210/26 to 5/3 | Controllers, headsets, Wi-Fi, AppImage, Flatpak, containers, the firewall, VPN and modems use them. The firewall's rare kinds of rules are closed since [E-483](../firewall/README.md) |
| `qrtr` | 11/0 | Wi-Fi 7 cards of Qualcomm (`ath12k`) and modems talk through it |
| `wireguard`, `ovpn`, `l2tp_ppp`, `pppox`, `vrf` | 17/0 and fewer | VPNs. `ip_vti`, `xfrm_interface` and the rest of IPsec stood here too; [E-482](../ipsec/README.md) closed them the same day |
| `vxlan`, `macvlan`, `vsock`, `team` | 19/7 and fewer | Containers and virtual machines; `team` is the way left to join two network cards |
| `can_raw` | 6/0 | Tools for cars and for steering wheel bases read raw frames |
| `sch_fq_pie`, `sch_dualpi2` | 3/2, 4/0 | Players who tune the network's delay use them (`net.core.default_qdisc`), and L4S needs `dualpi2`. The first list closed both; the review showed the cost |
| Helpers of the firewall for FTP, IRC, TFTP, PPTP and Windows' names | 2/0 and fewer | Old games and file shares. SIP (9/0) stood here too; [E-483](../firewall/README.md) closed it the same day |
| `ib_core` and what is above it (`rdma_rxe`, `siw`, `rpcrdma`, `irdma`) | 29/5 and fewer | Many names bring `ib_core`, and with it closed systemd would no longer load an RDMA card's parts. Making a software RDMA device needs root of the PC itself |
| File systems (`cifs`, `ntfs`, `xfs`, `f2fs`, ...) | 165/39 and fewer | A program can bring the module, but without root it cannot mount one of these, so it does not reach their code. `kafs` is closed because it brings `rxrpc` |

## What closing means, and what it does not

- The kernel asks for a module by an alias, for example `net-pf-2-proto-132` for SCTP. A `blacklist` line takes the aliases away. Loading by the module's name, and as another module's need, still works.
- `systemd-modules-load`, `modprobe@.service` and NetworkManager obey these lines for names too. So a line in `/etc/modules-load.d` does not bring a closed module back. The files say what does:
  `sudo modprobe NAME` until the next restart, or a copy of the file in `/etc/modprobe.d` without that module's line.
- `dev.tty.ldisc_autoload=0` does the same for line disciplines of serial ports (`n_gsm`, `slip`, `ppp_async` and others): only a program with `CAP_SYS_MODULE` can have one loaded. The kernel's default is 1.
  To take it back, a file of the same name in `/etc/sysctl.d` must say so; an empty one is not enough ([E-481](../../kernel-surface/README.md), point 1 of its review).
- Whoever already has root loads what they want. The lists keep a program from getting root; they do not hold somebody who has it.

## The independent review

A Claude session that had not seen the work read the lists, the check and the VM case with the sources of the kernel, kmod, systemd and NetworkManager, and tried the ways back.
It found nothing that breaks an ordinary game, and eleven points:

| Point | What was wrong | What came of it |
|---|---|---|
| 1 | The files said that a line in `/etc/modules-load.d` brings a module back. systemd obeys `blacklist` lines (`KMOD_PROBE_APPLY_BLACKLIST`, read in versions 260 and 262) | Text corrected before it reached `dev` |
| 2 | The VM case "with root" gave up root's real rights before it asked for kernel TLS | It asks for that first, as root |
| 3 | Six closed modules were never asked for in the VM, and the case did not say so | Three new ways of asking (encapsulating routes, extended matches, firewall helpers). The case names what is left and fails for any other |
| 4, 6 | Docker Swarm needs `xt_ipvs`, python-can's periodic sending needs `can_bcm` | Said in the file |
| 5 | `net.core.default_qdisc` cannot name a closed queue | `sch_fq_pie` and `sch_dualpi2` are open again; said in the file for the others |
| 7, 8 | Two ways in that the list did not know: firewall helpers by nftables' `ct helper` objects, and extended matches through the built-in filter `cgroup` | Seven helpers for H.323, SNMP, Amanda and SANE, and eight matches closed |
| 9 | `macsec`, `netdevsim`, `geneve`, `nlmon`, `vsockmon` and `nbd` belong on the list by its own measure; `ib_core` too | The six are closed. `ib_core` is not, see above |
| 10 | The check did not read `/usr/local/lib/modules-load.d`, and its message was false for a closed module | Both corrected |
| 11 | The comment about line disciplines named the wrong right | Corrected |

## In a VM

[Output](vm/case-7.3.9.txt) of the case `what-a-program-can-make-the-kernel-load`, on an image built from this change on the base with kernel 7.3.9 (2026-12-22, one of GitHub's machines, 22 checks passed, VIRTUAL).

| The image | A program asked for 219 aliases | Closed modules that came |
|---|---|---|
| as it is | without root | none; 137 others did |
| as it is | with root (its own namespaces, and kernel TLS with root's real rights) | none |
| with empty files of the same names in `/etc/modprobe.d` | without root | 80 of the 89 |
| after a restart without those files | without root | none |

- For nine modules no request is known: `act_meta_mark`, `act_meta_skbprio`, `act_meta_skbtcindex`, `l2tp_eth`, `nf_nat_amanda`, `nf_nat_h323`, `tipc`, `tipc_diag`, `xt_ipvs`. The case names them. That they stay away was not put to the test, only the build's check covers them.
- `modprobe NAME` as root still loads a closed module. A copy of the file in `/etc` without one module's line opens that module and no other (tried with `sctp`).
- A network bond is refused, for root too, and works with the empty file.
- A line discipline is not loaded for a program without root.
- An earlier run of the same day also saw none of the 89 with the image as it is, but its asking program made three mistakes (the wrong family for the firewall's helpers, one place for all filters, and a question that `tipc` never gets), so its
  run with the way back missed eight modules that should have come. The program was corrected.

## Not shown

- No PC has run this.
- That no game and no launcher uses a closed module comes from the image's list of files and from knowledge of these programs. No game was run with it.
- Flaws in the parts that stay open, and in the kernel's built-in part, are not touched by this.
- The numbers count records by file name. A file whose name fits no module is in none of them.
