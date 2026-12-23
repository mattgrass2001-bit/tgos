# ESP, AH and IPComp closed to programs (E-482, D-223)

2026-12-22, for the version after 0.1.10. The [wider list](../wider/README.md) left IPsec open: its record counted the parts for IPsec's encryption, saw few flaws in them, and named VPNs as the reason. This page corrects that.

## Why

IPsec encrypts the packets between two computers. Any program can set it up inside a network namespace of its own: the kernel then loads the module for the wanted part, for example `esp4`.

- Two public programs of May 2026 become root this way: ["Dirty Frag"](https://thehackernews.com/2026/05/linux-kernel-dirty-frag-lpe-exploit.html) (CVE-2026-43284) and ["Fragnesia"](https://tuxcare.com/blog/fragnesia-cve-2026-46300/)
  (CVE-2026-46300). Both decrypt with ESP over the cached contents of a file that they may only read. Dirty Frag has a second half that uses RxRPC (CVE-2026-43500). The advice against both programs was to close `esp4`, `esp6` and
  `rxrpc`. TGOS had closed only `rxrpc` ([D-220](../../../../docs/decisions.md#d-220)). The sources of kernel 7.3.9 have the fixes of both ESP flaws.
- The part of the kernel that manages these connections (`net/xfrm`) had 75 records of flaws in 2026. It is built in and has no switch.
  With ESP, AH and IPComp closed a program without root cannot make such a connection. What it still reaches is under [What stays open](#what-stays-open).

## Who needs it

VPNs that use IPsec: IKEv1, IKEv2, L2TP/IPsec, and some companies' own (Check Point's, through the client `snx-rs`). Docker's encrypted networks between several computers use ESP too. The image has no program for them: NetworkManager's plugins in the base are OpenVPN and OpenConnect, WireGuard is a part of the kernel, and Tailscale is WireGuard. None of the four uses these modules. In
the base no other module needs one of the eleven (`modules.dep`), and no service that is switched on asks for one. A search for the modules' names finds `/etc/protocols` and programs that know the names of protocols, such as `tcpdump` and
`ethtool`. It cannot find a program that asks by kind: NetworkManager and `systemd-networkd` can make a `vti6` tunnel if somebody sets one up.

Somebody who adds strongSwan or libreswan needs an empty file `/etc/modprobe.d/tgos-closed-ipsec.conf`, or `sudo modprobe -a esp4 esp6` after each start. Neither program loads the modules itself: libreswan 5 no longer has the
part that did, and strongSwan has none (their sources, 2026-12-22). A VPN with a network device of its own needs the file, because the command does not open `xfrm_interface`. With the empty file the answer of `modprobe -D` has every
module again (UNIT); a VPN program was not run **[UNTESTED]**.

## What was closed

`esp4`, `esp6`, `esp4_offload`, `esp6_offload`, `ah4`, `ah6`, `ipcomp`, `ipcomp6`, and the network devices that lead into IPsec: `xfrm_interface`, `ip_vti`, `ip6_vti`. With them 100 modules are closed ([E-483](../firewall/README.md) made it 142 the same day).
`modules-check.py` passes on the real index of the base with the file, and names 14 ways to these modules without it (UNIT). The kernel asks for the two offload
parts only when ESP is there already, so in a VM with ESP closed their two lines are not put to the test; that check does it.

## Requests by a module's own name

A `blacklist` line takes away a module's aliases, not its name. So the sources of kernel 7.3.9 were searched for every place that asks for a module by name ([list](requests-by-name.txt), [tool](../tools/by-name.py)). (These are
the plain sources; the image runs them with the patches of the project OGC, which were not read.) None opens a closed module to a program without root:

- `dlm` asks for `sctp`, but only after root has set up a cluster.
- `br2684` and `pppoatm`, which need `atm`, are asked for through a socket of `atm`, and that is closed.
- `ip_vs_...` and the transports of `rds` are asked for only by `ip_vs` and `rds`, which are closed.
- `xfrm_iptfs` is asked for after ESP is there.
- `x_tables` puts a name together from `ip`, `ip6`, `x`, `eb` or `arp`, then `t_`, then what the program wrote. No module closed here has such a name but `xt_ipvs`, which is asked for as `ipt_ipvs` or `ip6t_ipvs`. Those are aliases, and closed. [E-483](../firewall/README.md) closed four with such names, and needed one more line for each.
- Where the whole name is a variable, the names are the kernel's own (`nf_log_syslog`, or the address translator of a helper that is there already). For a network device's name the kernel wants root's right to load modules
  (`net/core/dev_ioctl.c`).

## What stays open

These parts are built in, and a program in a network namespace of its own reaches them without a module. An independent reader of the sources found them; none was tried.

- The rules that say which packets to encrypt (`XFRM_MSG_NEWPOLICY`, the socket option `IP_XFRM_POLICY`). 14 of the 75 records name `xfrm_policy.c`.
- Unfinished connections (`XFRM_MSG_ALLOCSPI`), and the two kinds that Mobile IPv6 uses.
- ESP inside TCP (`espintcp`, 7 of the 75 records): a TCP socket can be switched to it. Without `esp4` or `esp6` nothing decrypts what it receives.

## What else was looked at

- **Sockets for the kernel's own encryption (`AF_ALG`).** "Copy Fail" (CVE-2026-31431, public) came through them. They are built in. Since version 7.3 the kernel lets a program without root use only a short list of
  algorithms by itself (`crypto.af_alg_restrict`, 1 by default); nothing in the image changes that. The value 2 would turn them off for Bluetooth's service too, so TGOS leaves it.
- **`xfrm_user`**, the way in which programs ask for such connections, is built in and cannot be closed by a file.

## In a VM

[Output](vm/case-7.3.9.txt) of the case `what-a-program-can-make-the-kernel-load`, on an image built from this change on the base with kernel 7.3.9 (2026-12-22, one of GitHub's machines, all checks passed, VIRTUAL). 100 modules were closed.

| The image | A program asked for 227 aliases | Closed modules that came |
|---|---|---|
| as it is | without root | none; 133 others did |
| as it is | with root (its own namespaces, and kernel TLS with root's real rights) | none |
| with empty files of the same names in `/etc/modprobe.d` | without root | 91 of the 100, all eleven of IPsec among them |
| after a restart without those files | without root | none |

For the other nine no request is known; they are the ones that the [wider list](../wider/README.md#in-a-vm) names. No IPsec VPN was set up in the VM.

## Not shown

No PC has run this. No VPN program was tried with the way back.
