# IPsec closed to programs (E-482, D-223)

2026-12-22, for the version after 0.1.9. The [wider list](../wider/README.md) left IPsec open: its record counted the parts for IPsec's encryption, saw few flaws in them, and named VPNs as the reason. This page corrects that.

## Why

IPsec encrypts the packets between two computers. Any program can set it up inside a network namespace of its own: the kernel then loads the module for the wanted part, for example `esp4`.

- Two public programs of May 2026 become root this way: ["Dirty Frag"](https://thehackernews.com/2026/05/linux-kernel-dirty-frag-lpe-exploit.html) (CVE-2026-43284) and ["Fragnesia"](https://tuxcare.com/blog/fragnesia-cve-2026-46300/)
  (CVE-2026-46300). Both decrypt with ESP over the cached contents of a file that they may only read. The advice against both was to close `esp4` and `esp6`. Kernel 7.3.9 has both fixes.
- The part of the kernel that manages these connections (`net/xfrm`) had 75 records of flaws in 2026. It is built in and has no switch. But with ESP, AH and IPComp closed no such connection can be made, and most of that code has nothing to work on.

## Who needs it

VPNs of the kinds IKEv2 and L2TP/IPsec. The image has no program for them: NetworkManager's plugins in the base are OpenVPN and OpenConnect, WireGuard is a part of the kernel, and Tailscale is WireGuard. None of the four uses these modules. The base
was searched for the modules' names in its settings, services and programs: only `/etc/protocols` and programs that know the names of protocols (`tcpdump`, `ethtool`, `dbus-daemon`, `tailscaled`) hold one.

Somebody who adds strongSwan or libreswan needs an empty file `/etc/modprobe.d/tgos-closed-ipsec.conf`. libreswan loads the modules by name when it starts; whether that is enough was not tried **[UNTESTED]**.

## What was closed

`esp4`, `esp6`, `esp4_offload`, `esp6_offload`, `ah4`, `ah6`, `ipcomp`, `ipcomp6`, and the network devices that lead into IPsec: `xfrm_interface`, `ip_vti`, `ip6_vti`. With them 100 modules are closed.
`modules-check.py` passes on the real index of the base with the file, and names 14 ways to these modules without it (UNIT).

## Requests by a module's own name

A `blacklist` line takes away a module's aliases, not its name. So the sources of kernel 7.3.9 (`net`, `fs`, `crypto`, `kernel`, `security`, `drivers/net`) were searched for places that ask for a module by its own
name ([list](requests-by-name.txt), [tool](../tools/by-name.py)). There are 24, and none opens a closed module to a program without root:

- `dlm` asks for `sctp`, but only after root has set up a cluster.
- `br2684` and `pppoatm`, which need `atm`, are asked for through a socket of `atm`, and that is closed.
- `xfrm_iptfs` is asked for after ESP is there.

In 19 other places the whole name is put together when the kernel runs. It is then one of the firewall's own parts (`nf_log_syslog`, or the address translator of a helper that is there already), a name with a prefix that only aliases have
(`ipt_ipvs`), or, for a network device's name, a request that wants root's right to load modules (`net/core/dev_ioctl.c`).

## What else was looked at

- **Sockets for the kernel's own encryption (`AF_ALG`).** "Copy Fail" (CVE-2026-31431, public) came through them. They are built in. Since version 7.3 the kernel lets a program without root use only a short list of
  algorithms by itself (`crypto.af_alg_restrict`, 1 by default); nothing in the image changes that. The value 2 would turn them off for Bluetooth's service too, so TGOS leaves it.
- **`xfrm_user`**, the way in which programs ask for such connections, is built in and cannot be closed by a file.

## In a VM

@@VM482@@

## Not shown

No PC has run this. No VPN program was tried with the way back.
