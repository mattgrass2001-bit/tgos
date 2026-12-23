# The firewall's rarely used parts closed to programs (E-483, D-224)

2026-12-22, for the version after 0.1.10. The [wider list](../wider/README.md) left the firewall open as a whole, because containers, virtual machines, VPN programs and firewalld use it. Its VM case could not ask for the firewall's parts
either: about 130 of the modules under "cannot ask for" were the firewall's. This page looks at them one by one.

## Why

Any program can set up a firewall inside a network namespace of its own, and each kind of rule brings its module. The 42 modules below, with `nf_synproxy_core`, which only three of them bring, had 45 records of flaws in 2026 and 3 in 2025:
`nf_conntrack_sip` 9, `nf_nat_sip` 6, `nf_conntrack_bridge`, `nf_synproxy_core` and `nfnetlink_osf` 4 each, `nft_fwd_netdev` and `nft_tunnel` 3 each. `nf_tables` (26) and `nf_conntrack` (24), the two with the most, stay open.

## What was closed

| Part | Modules |
|---|---|
| nftables: copies of packets to another place, rules on one card's way in, guesses about the other side's system, protection of a server from floods of connections, tunnels set by rules | `nft_dup_ipv4`, `nft_dup_ipv6`, `nft_dup_netdev`, `nft_fwd_netdev`, `nft_fib_netdev`, `nft_reject_netdev`, `nft_osf`, `nft_synproxy`, `nft_tunnel` |
| What `nfacct` and `conntrackd` ask for, and the list of systems for the guesses | `nfnetlink_acct`, `nfnetlink_cthelper`, `nfnetlink_cttimeout`, `nfnetlink_osf` |
| iptables, targets | `xt_AUDIT`, `xt_CONNSECMARK`, `xt_SECMARK`, `xt_HMARK`, `xt_LED`, `xt_NETMAP`, `xt_RATEEST`, `xt_TCPOPTSTRIP`, `xt_TEE`, `xt_IDLETIMER`, `ip6t_NPT`, `ipt_SYNPROXY`, `ip6t_SYNPROXY` |
| iptables, matches | `xt_cluster`, `xt_connlabel`, `xt_cpu`, `xt_dccp`, `xt_devgroup`, `xt_ecn`, `xt_l2tp`, `xt_nfacct`, `xt_osf`, `xt_rateest`, `xt_realm`, `xt_sctp`, `ip6t_hbh` |
| Help for telephone programs (SIP) behind the PC | `nf_conntrack_sip`, `nf_nat_sip` |
| The state of connections, for packets that cross a bridge | `nf_conntrack_bridge` |

With them 142 modules are closed. `modules-check.py` passes on the real index of the base with the file, and names 72 ways to these modules without it (UNIT).

### Five that the kernel asks for by their own names

The kernel puts `ip6t_` or `ipt_` in front of the name of a match or target that a program wrote. So whoever asks for the match `hbh` makes it ask for `ip6t_hbh`, which is the module's own name, and a `blacklist` line stops aliases only.
`ip6t_NPT`, the two `SYNPROXY` and `nf_conntrack_bridge` are the same. A line `alias ip6t_hbh ip6t_hbh` makes the name an alias, and then the `blacklist` line holds. `modprobe` 31 with the base's real index would load all five without that line and
none with it (dry run, nothing was loaded). The price: root's `modprobe ip6t_hbh` does nothing either. `modules-check.py` now stops a build in which a closed module of this kind lacks the line, and the VM tool asks for these names too.

The base has 35 modules with such names (`ipt_`, `ip6t_`, `ebt_`, `arpt_`). They have no alias of their own, so the count of 493 in the wider list does not know them. The other 31 stay open: `REJECT`, `rpfilter`, `ah`, `rt` and the like, and what
`ebtables` uses.

## Who uses one of them

The sources of the base's programs and of about thirty others were searched: Podman's Netavark, ufw, Tailscale, Mullvad, ProtonVPN, NordVPN, PIA, OpenSnitch, Portmaster, fail2ban, CrowdSec, sing-box, mihomo, Xray, KDE Connect, Sunshine, linux-wifi-hotspot,
sqm-scripts, Waydroid and Android's `netd` among them. These uses were found:

| Program | What it uses | When |
|---|---|---|
| NetworkManager | `nft_fwd_netdev` | A bond with `balance-slb`. A bond needs `tgos-closed-tls.conf` opened first; this one needs the firewall's file as well |
| firewalld | `xt_AUDIT`, `xt_sctp`, `xt_dccp` | Only with `FirewallBackend=iptables` (the default is nftables), for rules with `audit`, SCTP or DCCP |
| firewalld | `nf_conntrack_sip` | The service `sip`, which no zone of the base has on. firewalld loads its helpers with `modprobe NAME`, and that still works (read, not tried) |
| Docker, libvirt | `xt_sctp` | A published SCTP port; a filter for a virtual machine that names SCTP ports |
| Docker Swarm with nftables, in a version after 29.6.0 | `nft_fwd_netdev` | Its load balancer; by its source it falls back to address translation |

**One refused rule can take the whole set with it.** `nft -f` applies a file as a whole or not at all, and `iptables-restore` a table. A firewall script of the player's own that uses a closed part then leaves the PC without that script's rules. nft says only
"Could not process rule: No such file or directory".

## What stays open, and why

- **`nft_meta_bridge`** (2 records) and `nft_reject_bridge`. In a table for bridges the kernel hands every `meta` question to `nft_meta_bridge`. Without it a filter of `ebtables` or of a virtual network that names a network card fails
  (`nft_meta_select_ops` in `net/netfilter/nft_meta.c`, read, not tried).
- **`nft_flow_offload`** and `nf_flow_table_inet`. firewalld has a setting for them (`NftablesFlowtable`, off).
- **`xt_policy`, `xt_esp`, `xt_ipcomp`, `nft_xfrm`.** IPsec VPNs set rules with them. Whoever opens [IPsec](../ipsec/README.md) should not have to open a second file.
- **`xt_bpf`, `xt_owner`, `xt_u32`, `xt_quota`, `xt_socket`.** Android's `netd` sets rules with them, and Waydroid runs Android. (`xt_IDLETIMER` too, but since 7.3.9 the kernel refuses it outside the PC's own network, so Android does not get it either way.)
- **`ip_set`** (8 and 1 records) and its kinds. Lists of blocked addresses and `fail2ban` use it. Some kinds are rare (`bitmap:*`, `hash:net,net`, `hash:ip,mark`); they were not looked at one by one.
- **`nft_queue`, `nft_socket`, `nft_tproxy`, `xt_cgroup`, `xt_connmark`** and the rest: firewalls that ask per program, and the locks of VPN programs.

## Another way that was looked at and rejected

SELinux could take the right to change networks (`net_admin`) away from ordinary programs in their own namespaces. That would close everything here at once, also `nf_tables` itself. The base's policy was compiled from its own sources and
asked (`sesearch`, 2026-12-22):

- Ordinary programs run as `unconfined_t`. They may start a program in any other domain, and several of them need the right, Podman's `container_runtime_t` first of all. `runcon` or `podman unshare` is then enough to have it back. An attack
  program made for this system would lose nothing; only one made for others would fail.
- Bubblewrap needs the right to switch on the loopback device of a sandbox without network. Every Flatpak without network access would stop starting, unless Bubblewrap got a domain of its own.

So it costs a change of the base's SELinux policy, which TGOS does not touch, and gives a lock with the key beside it. Ubuntu does the like with AppArmor.

## Review

An independent reviewer read the first version (36 modules). It found the requests by a module's own name, which neither the build's check, nor the VM tool, nor the search tool had seen: two of the 36 were not closed. It found NetworkManager's
and firewalld's uses, the whole set that one rule takes with it, SIP and the two `SYNPROXY` as candidates, and a reason for `xt_IDLETIMER` that no longer holds. All of it is taken in above.

## In a VM

[Output](vm/case-7.3.9.txt) of the case `what-a-program-can-make-the-kernel-load`, on an image built from this change on the base with kernel 7.3.9 (2026-12-22, one of GitHub's machines, all 22 checks passed, VIRTUAL). 142 modules were closed.

| The image | A program asked for 482 aliases | Closed modules that came |
|---|---|---|
| as it is | without root | none; 241 others did |
| as it is | with root (its own namespaces, and kernel TLS with root's real rights) | none |
| with empty files of the same names in `/etc/modprobe.d` | without root | 133 of the 142 |
| after a restart without those files | without root | none |

No request is known for the other nine: `act_meta_mark`, `act_meta_skbprio`, `act_meta_skbtcindex`, `l2tp_eth`, `nf_nat_amanda`, `nf_nat_h323`, `nf_nat_sip`, `tipc` and `tipc_diag`.

[Output](vm/networks-7.3.9.txt) of the case `networks-that-people-use` (all 13 checks passed, VIRTUAL; this image also had the 13 modules of [D-235](../../../../docs/decisions.md) closed): containers of root and of the user in networks of their own, common
rules of iptables, ip6tables, ebtables and nftables, a hotspot of NetworkManager, WireGuard for the whole traffic, Waydroid's network and a sandbox without network all worked, and none of them brought a closed module. A rule with a closed part (`TEE`)
was refused until root loaded the module by its name. In an earlier run the user's container did not start. The reason was the lab's own account, which had no ranges of user numbers; an account made with `useradd` has them, the account that TGOS's installer makes has them too (seen in a VM, `lab/install-cases.py`), and the lab's has them now.

## Not shown

No PC has run this. The kernel's sources read are the plain 7.3.9; the image's kernel has patches of the project OGC, which were not read. That a program does not use a closed part comes from a search of its source, not from running it.
