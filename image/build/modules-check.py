#!/usr/bin/python3
"""Stop the build if a program can still make the kernel load a module that TGOS closes (KI-212, KI-214, KI-261, KI-263; D-220, D-221, D-223 to D-235, D-243, D-260).

A program without root can make the kernel load a module: it opens a socket of a family that no loaded module handles, or asks for a kind of network device in a network
namespace of its own, and the kernel starts `modprobe` with an alias, for example `net-pf-21` for RDS. A line `blacklist NAME` in modprobe.d takes NAME's aliases away. It does
not stop another module that needs NAME, so that one must be closed too. CLOSED below names the modules, and this check reads what the image has as `modprobe` does:
  * each closed module is a module of every kernel in the image. One that is built in cannot be closed by a file, and one that is gone was renamed or is no longer needed here;
  * no alias that a program can ask for loads a closed module, by itself or as what another module needs. Aliases and needs (softdep) in modprobe.d count too;
  * no `install` line of modprobe.d names a closed module: such a line runs a command in place of loading a module, and this check does not follow commands;
  * nothing in modules-load.d brings one at the start of the PC as what another module needs. A line with a closed module's own name does nothing: systemd obeys `blacklist` there
    too. Bazzite has such a line for vhba, and with it the owner's empty file in /etc/modprobe.d is enough to have the virtual drives back;
  * the image's kernel parameters name `module_blacklist=` once at most: the kernel keeps only the last word of that name, and Protected Gaming Mode uses it (D-243);
  * no unit and no udev rule runs `modprobe` or `insmod` with a closed module's own name, which `blacklist` does not stop. (`modprobe -b` obeys it, and so does modprobe@.service. What a
    script does inside is not read: os-prober's loads ntfs, minix, hfs and ufs when root makes a new boot menu.)
Some modules the kernel asks for by their own names (OWN_NAMES): the firewall puts `ip6t_` before what a program wrote, for example. `blacklist` does not stop a name, but it does stop an
alias, so such a module needs the line `alias NAME NAME` as well.
An alias with a colon (pci:..., usb:...) stands for hardware. A driver that needs a closed module still loads it, or the network card would stop working; those are printed. A closed
module's own aliases for hardware do nothing: udev obeys `blacklist`.
On the image itself (--root /) the real `modprobe` is asked as well, for every alias without a colon, and must name no closed module.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

CLOSED = tuple("""
    bonding tls
    sctp sctp_diag rds smc smc_diag tipc tipc_diag rxrpc kafs af_key kcm atm mpls_router mpls_iptunnel l2tp_ip l2tp_ip6 l2tp_eth nfc
    ieee802154_socket ieee802154_6lowpan can_bcm can_isotp can_j1939 vcan vxcan openvswitch ip_vs xt_ipvs batman_adv gtp pfcp amt
    bareudp hsr geneve macsec nbd nf_conntrack_h323 nf_nat_h323 nf_conntrack_snmp nf_nat_snmp_basic nf_conntrack_amanda nf_nat_amanda
    nf_conntrack_sane virt_wifi netdevsim nlmon vsockmon
    esp4 esp6 esp4_offload esp6_offload ah4 ah6 ipcomp ipcomp6 xfrm_interface ip_vti ip6_vti
    nft_dup_ipv4 nft_dup_ipv6 nft_dup_netdev nft_fwd_netdev nft_fib_netdev nft_reject_netdev nft_osf nft_synproxy nft_tunnel nfnetlink_acct
    nfnetlink_cthelper nfnetlink_cttimeout nfnetlink_osf xt_AUDIT xt_CONNSECMARK xt_SECMARK xt_HMARK xt_LED xt_NETMAP xt_RATEEST xt_TCPOPTSTRIP xt_TEE
    xt_IDLETIMER xt_cluster xt_connlabel xt_cpu xt_dccp xt_devgroup xt_ecn xt_l2tp xt_nfacct xt_osf xt_rateest xt_realm xt_sctp nf_conntrack_sip
    nf_nat_sip ip6t_hbh ip6t_NPT ipt_SYNPROXY ip6t_SYNPROXY nf_conntrack_bridge
    sch_cbs sch_choke sch_drr sch_etf sch_ets sch_gred sch_hfsc sch_hhf sch_multiq sch_plug sch_qfq sch_red
    sch_sfb sch_taprio cls_basic cls_flow cls_route
    em_canid em_cmp em_ipset em_ipt em_meta em_nbyte em_text em_u32 act_connmark act_ct act_ctinfo act_gate act_ife act_meta_mark act_meta_skbprio
    act_meta_skbtcindex act_mpls act_nat act_sample act_simple act_skbmod act_tunnel_key
    ntfs ocfs2 ocfs2_dlmfs gfs2 dlm nilfs2 hfs minix ufs affs befs romfs vhba
    vsock_loopback vmw_vsock_vmci_transport hv_sock vsock_diag
    ryzen_smu
""".split())
MODPROBE_DIRS = ("etc/modprobe.d", "run/modprobe.d", "usr/local/lib/modprobe.d", "usr/lib/modprobe.d", "lib/modprobe.d")       # kmod's order: the first file of a name wins
LOAD_DIRS = ("etc/modules-load.d", "run/modules-load.d", "usr/local/lib/modules-load.d", "usr/lib/modules-load.d")
RUN_DIRS = tuple(f"{d}/{kind}" for d in ("etc", "usr/lib") for kind in ("systemd/system", "systemd/user", "udev/rules.d"))
BY_NAME = re.compile(r"\b(?:modprobe|insmod)\b(?!@)([^;|&\"']*)")                 # up to the end of the command
OWN_NAMES = re.compile(r"(ipt|ip6t|ebt|arpt)_.+|nf_conntrack_bridge")             # evidence/fixes/closed-modules/ipsec/requests-by-name.txt
CONTROL = "rtnl-link-wireguard", "wireguard.ko"                                  # an alias that must be answered, or the answers of modprobe prove nothing


def norm(name: str) -> str:
    return name.replace("-", "_")


def module_name(path: str) -> str:
    return norm(path.rsplit("/", 1)[-1].split(".ko")[0])


def config(root: Path) -> list[list[str]]:
    """The lines of the image's modprobe.d, in words. A file hides the files of the same name in the later folders; kmod leaves hidden files (.x.conf) out."""
    files: dict[str, Path] = {}
    for d in MODPROBE_DIRS:
        for f in sorted((root / d).glob("*.conf")):
            if not f.name.startswith("."):
                files.setdefault(f.name, f)
    text = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files.values())
    return [w for w in map(str.split, text.replace("\\\n", " ").splitlines()) if w and not w[0].startswith("#")]


def softdeps(lines: list[list[str]]) -> list[tuple[str, set[str]]]:
    return [(norm(w[1]), {norm(m) for m in w[2:] if not m.endswith(":")}) for w in lines if len(w) > 2 and w[0] == "softdep"]     # softdep NAME pre: A B post: C


class Kernel:
    def __init__(self, folder: Path, lines: list[list[str]]):
        self.version = folder.name
        self.needs: dict[str, set[str]] = {}
        for line in (folder / "modules.dep").read_text().splitlines():
            path, _, needs = line.partition(":")
            self.needs[module_name(path)] = {module_name(p) for p in needs.split()}
        self.modules = set(self.needs)
        soft = [line.split() for line in (folder / "modules.softdep").read_text().splitlines()] if (folder / "modules.softdep").exists() else []
        for m, needs in softdeps(soft + lines):
            self.needs.setdefault(m, set()).update(needs)
        self.builtin = {module_name(line) for line in (folder / "modules.builtin").read_text().splitlines()}
        own = [line.split() for line in (folder / "modules.alias").read_text().splitlines()]
        self.aliases = [(w[1], norm(w[2])) for w in own + lines if len(w) == 3 and w[0] == "alias"]

    def loads(self, module: str) -> set[str]:
        """`module` and everything that comes with it."""
        todo, out = [module], set()
        while todo:
            m = todo.pop()
            if m not in out:
                out.add(m)
                todo.extend(self.needs.get(m, ()))
        return out

    def by_programs(self) -> list[tuple[str, str]]:
        """The aliases that do not stand for hardware, and the names that a program can have the kernel ask for. `alias tls tls` gives the module's own name, which only root's
        `modprobe tls` uses."""
        return [(a, m) for a, m in self.aliases if ":" not in a and norm(a) != m] + [(m, m) for m in sorted(self.modules) if OWN_NAMES.fullmatch(m)]


def kernels(root: Path, lines: list[list[str]]) -> list[Kernel]:
    return [Kernel(d, lines) for d in sorted((root / "usr/lib/modules").glob("*")) if (d / "modules.dep").exists()]


def judge(root: Path) -> tuple[list[str], list[str]]:
    """(what is wrong, the drivers of hardware that still load a closed module)."""
    lines, closed, bad, drivers = config(root), set(CLOSED), [], set()
    listed = {norm(w[1]) for w in lines if len(w) >= 2 and w[0] == "blacklist"}
    renamed = {norm(w[1]) for w in lines if len(w) == 3 and w[0] == "alias" and norm(w[1]) == norm(w[2])}
    if not (found := kernels(root, lines)):
        bad.append("no kernel with a modules.dep in /usr/lib/modules")
    for k in found:
        for m in CLOSED:
            if m in k.builtin:
                bad.append(f"{k.version}: {m} is built into the kernel; no file can close it")
            elif m not in k.modules:
                bad.append(f"{k.version}: there is no module {m}; it was renamed, or the line can go")
        for alias, m in k.by_programs():
            if (m not in listed or (alias == m and m not in renamed)) and (with_it := closed & k.loads(m)):
                bad.append(f"{k.version}: a program that asks for {alias} makes the kernel load {m}, and with it {', '.join(sorted(with_it))}")
        drivers |= {f"{m} ({', '.join(sorted(closed & k.loads(m)))})" for a, m in k.aliases if ":" in a and m not in listed and closed & k.loads(m)}
    for w in lines:
        if w[0] == "install" and closed & {norm(x) for x in re.findall(r"[\w-]+", " ".join(w[1:]))}:
            bad.append(f"modprobe.d has the line `{' '.join(w)[:200]}`, which this check cannot follow")
    for d in LOAD_DIRS:
        for f in sorted((root / d).glob("*.conf")):
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                if re.match(r"\s*[^#;\s]", line) and norm(line.strip()) not in listed and any(closed & k.loads(norm(line.strip())) for k in found):
                    bad.append(f"/{f.relative_to(root)} asks for {line.strip()} at the start of the PC")
    words = [w for f in sorted((root / "usr/lib/bootc/kargs.d").glob("*.toml")) for w in re.findall(r"\bmodule[-_]blacklist=[^\s\"',\]]*", re.sub(r"(?m)^\s*#.*", "", f.read_text()))]
    if len(words) > 1:
        bad.append(f"/usr/lib/bootc/kargs.d has {' and '.join(words)}; the kernel keeps only the last")
    for d in RUN_DIRS:
        for f in sorted(p for p in (root / d).rglob("*") if p.is_file()):
            for line in f.read_text(encoding="utf-8", errors="replace").replace("\\\n", " ").splitlines():
                for words in map(str.split, BY_NAME.findall(line) if re.match(r"\s*[^#;\s]", line) else ()):
                    if (named := closed & {module_name(w) for w in words}) and not any(re.fullmatch(r"-\w*b\w*|--use-blacklist", w) for w in words):
                        bad.append(f"/{f.relative_to(root)} loads {', '.join(sorted(named))} by name")
    return sorted(set(bad)), sorted(drivers)


def ask_modprobe(root: Path) -> list[str]:
    """What the image's own `modprobe` would load for every alias that a program can ask for: the kernel's own call, without loading anything (-D, which does not look at what the
    running kernel has loaded). The answers name files, and one that names a closed module is wrong."""
    bad = []
    for k in kernels(root, config(root)):
        aliases = sorted({a for a, _ in k.by_programs() if not re.search(r"[*?\[]", a)})
        said = subprocess.run(["modprobe", "-S", k.version, "-a", "-D", "--", *aliases], capture_output=True, text=True).stdout
        if CONTROL[1] not in said:
            bad.append(f"{k.version}: modprobe does not answer {CONTROL[0]} with {CONTROL[1]}, so its answers prove nothing")
        bad += [f"{k.version}: modprobe would run `{line.strip()[:200]}` for a program" for line in said.splitlines()
                if set(CLOSED) & {module_name(w) for w in line.split() if ".ko" in w}]
    return sorted(set(bad))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=Path("/"))
    a = ap.parse_args()
    bad, drivers = judge(a.root)
    if a.root.resolve() == Path("/"):
        bad += ask_modprobe(a.root)
    if bad:
        print("modules-check: a program can make the kernel load a module that TGOS closes (D-220):", *bad, sep="\n  ", file=sys.stderr)
        return 1
    print(f"modules-check: no program can make the kernel load {', '.join(CLOSED)}. Drivers of hardware that still do: {', '.join(drivers) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
