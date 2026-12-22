# The firewall's rarely used parts closed to programs (E-483, D-224)

2026-12-22, for the version after 0.1.9. The [wider list](../wider/README.md) left the firewall open as a whole, because containers, virtual machines, VPN programs and firewalld use it. Its VM case counted 128 modules as "cannot ask for",
and most of them were the firewall's. This page looks at them one by one.

## Why

Any program can set up a firewall inside a network namespace of its own, and each kind of rule brings its module. The 36 modules below had 22 records of flaws in 2026 and 3 in 2025 ([list](../wider/flaws-by-module.txt)): `nfnetlink_osf` 4,
`nft_fwd_netdev` and `nft_tunnel` 3 each, `ip6t_hbh`, `nfnetlink_cttimeout`, `xt_dccp` and `xt_rateest` 2 each. That is less than what stays open (`nf_tables` 26, `nf_conntrack` 24), but closing them costs a gaming PC nothing that we know of.

## What was closed

| Part | Modules |
|---|---|
| nftables: copies of packets to another place, rules on one card's way in, guesses about the other side's system, protection of a server from floods of connections, tunnels set by rules | `nft_dup_ipv4`, `nft_dup_ipv6`, `nft_dup_netdev`, `nft_fwd_netdev`, `nft_fib_netdev`, `nft_reject_netdev`, `nft_osf`, `nft_synproxy`, `nft_tunnel` |
| What `nfacct` and `conntrackd` ask for, and the list of systems for the guesses | `nfnetlink_acct`, `nfnetlink_cthelper`, `nfnetlink_cttimeout`, `nfnetlink_osf` |
| iptables, targets | `xt_AUDIT`, `xt_CONNSECMARK`, `xt_SECMARK`, `xt_HMARK`, `xt_LED`, `xt_NETMAP`, `xt_RATEEST`, `xt_TCPOPTSTRIP`, `xt_TEE`, `ip6t_NPT` |
| iptables, matches | `xt_cluster`, `xt_connlabel`, `xt_cpu`, `xt_dccp`, `xt_devgroup`, `xt_ecn`, `xt_l2tp`, `xt_nfacct`, `xt_osf`, `xt_rateest`, `xt_realm`, `xt_sctp`, `ip6t_hbh` |

With them 136 modules are closed. `modules-check.py` passes on the real index of the base with the file, and names 61 ways to these modules without it (UNIT).

## What stays open, and why

- **`nft_meta_bridge`** (2 records) and `nft_reject_bridge`. In a table for bridges the kernel hands every question about a packet's network card to `nft_meta_bridge`. Without it a filter of `ebtables` or of a virtual network that names a card fails
  (`nft_meta_select_ops` in `net/netfilter/nft_meta.c`, read, not tried).
- **`nf_conntrack_bridge`** (4 records). The kernel asks for it by its own name, and a `blacklist` line does not stop that ([list](../ipsec/requests-by-name.txt)).
- **`nft_flow_offload`** and `nf_flow_table_inet`. firewalld has a setting for them (`NftablesFlowtable`, off).
- **`xt_u32`, `xt_policy`, `xt_esp`, `xt_ipcomp`, `nft_xfrm`.** Docker's encrypted networks and IPsec VPNs set rules with them. Whoever opens [IPsec](../ipsec/README.md) should not have to open a second file.
- **`xt_bpf`, `xt_owner`, `xt_IDLETIMER`, `xt_quota`, `xt_socket`.** Android sets rules with them, and Waydroid runs Android.
- **`ip_set`** (8 and 1 records) and its kinds. Lists of blocked addresses and `fail2ban` use it.
- **`nft_queue`, `nft_socket`, `nft_tproxy`, `xt_cgroup`, `xt_connmark`** and the rest: firewalls that ask per program, and the locks of VPN programs.

The programs of the base that name firewall parts were searched for the closed ones: firewalld, Netavark (Podman's networks), `waydroid-net.sh` and Tailscale. Only firewalld's flow table came up, and it stays open. What programs outside the
image use comes from knowledge of them, not from a test.

## Another way that was looked at and rejected

SELinux could take the right to change networks (`net_admin`) away from ordinary programs in their own namespaces. That would close everything here at once, also `nf_tables` itself. The base's policy was compiled from its own sources and
asked (`sesearch`, 2026-12-22):

- Ordinary programs run as `unconfined_t`. They may start a program as `container_runtime_t`, Podman's domain, which needs the right. `runcon` or `podman unshare` is then enough to have it back. An attack program made for this
  system would lose nothing; only one made for others would fail.
- Bubblewrap needs the right to switch on the loopback device of a sandbox without network. Every Flatpak without network access would stop starting, unless Bubblewrap got a domain of its own.

So it costs a change of the base's SELinux policy, which TGOS does not touch, and gives a lock with the key beside it. Ubuntu does the like with AppArmor.

## In a VM

@@VM483@@

## Not shown

No PC has run this. No container, virtual machine, Waydroid or VPN program was run with this file.
