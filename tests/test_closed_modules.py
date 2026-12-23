"""image/build/modules-check.py and TGOS's modprobe.d files (KI-261, D-220, D-221): no program makes the kernel load a module that TGOS closes.

The kernel here is a small one: the index lines of the closed modules, of what they need and of a few others, cut from the module indexes of 7.3.9-ogc1.1.fc45.x86_64
(tests/fixtures/kernel-modules; evidence/fixes/closed-modules/ has the runs on the whole base). `modprobe` is a stand-in, a program that answers as kmod does for these
lines."""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tgos.policy import cmdline

REPO = Path(__file__).resolve().parents[1]
FILES = REPO / "image/files/usr/lib/modprobe.d"
CHECK = REPO / "image/build/modules-check.py"
KVER = "7.3.9-ogc1.1.fc45.x86_64"
INDEXES = REPO / "tests/fixtures/kernel-modules"
spec = importlib.util.spec_from_file_location("modules_check", CHECK)
mc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mc)

ALIAS = (INDEXES / "modules.alias").read_text()
HARDWARE = ["csiostor (tls)", "cxgb4 (tls)", "mlx5_core (tls)"]
MODPROBE = '''#!{python}
# As kmod: an alias of a module that a blacklist line names is not followed, a module's own name is (if no line makes it an alias), and what a module needs comes with it.
import re, sys
sys.path.insert(0, {folder!r})
from pathlib import Path
import importlib.util
spec = importlib.util.spec_from_file_location("mc", {check!r}); mc = importlib.util.module_from_spec(spec); spec.loader.exec_module(mc)
root = Path({root!r}); lines = mc.config(root); k = mc.kernels(root, lines)[0]
paths = {{mc.module_name(l.split(":")[0]): l.split(":")[0] for l in (root / "usr/lib/modules/{kver}/modules.dep").read_text().splitlines()}}
closed = {{mc.norm(w[1]) for w in lines if w[0] == "blacklist"}}
assert sys.argv[1:6] == ["-S", "{kver}", "-a", "-D", "--"], sys.argv
for a in sys.argv[6:]:
    for m in [a] if a in paths and ['alias', a, a] not in lines else [m for x, m in k.aliases if x == a and m not in closed]:
        for n in k.loads(m):
            print("insmod /lib/modules/{kver}/" + paths[n])
'''


@pytest.fixture
def image(tmp_path):
    root = tmp_path / "image"
    folder = root / "usr/lib/modules" / KVER
    folder.mkdir(parents=True)
    for name in ("dep", "alias", "softdep"):
        shutil.copy(INDEXES / f"modules.{name}", folder)
    (folder / "modules.builtin").write_text("kernel/fs/ext4/ext4.ko\nkernel/net/ipv6/ipv6.ko\n")
    (root / "etc/modprobe.d").mkdir(parents=True)
    (root / "etc/modules-load.d").mkdir()
    (root / "etc/modules-load.d/vhba.conf").write_text("# Load vhba.ko at boot\nvhba\n")                    # Bazzite's own
    (root / "usr/lib/modules-load.d").mkdir()
    (root / "usr/lib/modules-load.d/ryzen_smu.conf").write_text("ryzen_smu\n")                              # the same
    shutil.copytree(FILES, root / "usr/lib/modprobe.d")
    return root


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text() if path.exists() else ""
    assert old in text and (old or not text)
    path.write_text(text.replace(old, new, 1) if old else new)


def test_the_files_close_every_module_of_the_check_and_nothing_else(image):
    lines = [w for f in sorted(FILES.glob("*")) for w in map(str.split, f.read_text().splitlines()) if w and not w[0].startswith("#")]
    assert {w[0] for w in lines} == {"blacklist", "alias"} and sorted(w[1] for w in lines if w[0] == "blacklist") == sorted(mc.CLOSED)
    assert [w[1:] for w in lines if w[0] == "alias"] == [[m, m] for m in mc.CLOSED if mc.OWN_NAMES.fullmatch(m)]
    assert mc.judge(image) == ([], HARDWARE)


def test_without_the_files_each_request_of_a_program_is_named(image):
    shutil.rmtree(image / "usr/lib/modprobe.d")
    bad, _ = mc.judge(image)
    bad.remove("/etc/modules-load.d/vhba.conf asks for vhba at the start of the PC")
    bad.remove("/usr/lib/modules-load.d/ryzen_smu.conf asks for ryzen_smu at the start of the PC")
    needs = {mc.module_name(m): {mc.module_name(n) for n in n.split()} | {mc.module_name(m)} for m, n in (line.split(":") for line in (INDEXES / "modules.dep").read_text().splitlines())}
    asked = {a: m for _, a, m in map(str.split, ALIAS.splitlines()[1:]) if ":" not in a and a != m}
    own = {m for m in mc.CLOSED if mc.OWN_NAMES.fullmatch(m)}
    assert {re.search(r"asks for (\S+)", b)[1] for b in bad} == {a for a, m in asked.items() if needs[m] & set(mc.CLOSED)} | own and len(bad) > 90 and len(own) == 5
    assert f"{KVER}: a program that asks for rtnl-link-bond makes the kernel load bonding, and with it bonding, tls" in bad


# What programs without root, or parts of the kernel, ask for by such a name and people use: Qualcomm's Wi-Fi 6 and 7 cards (their driver opens a socket of qrtr), VPNs, containers,
# virtual machines, Waydroid, game streaming. The reasons are in D-221.
KEPT = """qrtr l2tp_ppp pppox ppp_generic wireguard xfrm_user ovpn tun veth bridge macvlan ipvlan vxlan vrf ip_gre ip6_gre vsock nf_tables nft_ct nft_nat nft_masq nft_fib_inet nft_reject_inet nft_meta_bridge nft_compat nft_queue nft_socket nft_flow_offload nfnetlink nfnetlink_queue ip_set
    xt_MASQUERADE xt_addrtype xt_conntrack xt_mark xt_connmark xt_multiport xt_CHECKSUM xt_TCPMSS xt_u32 xt_policy xt_bpf xt_owner xt_cgroup xt_physdev ipt_ah
    can_raw uhid rfcomm bnep hidp sch_cake sch_fq_codel sch_fq_pie sch_dualpi2 sch_htb sch_tbf sch_ingress cls_u32 cls_fw cls_flower cls_bpf cls_matchall act_mirred act_police act_gact act_bpf overlay fuse nf_conntrack_ftp nf_conntrack_netbios_ns nf_conntrack_pptp
    btrfs ext4 xfs f2fs vfat exfat ntfs3 hfsplus jfs isofs udf squashfs erofs cifs nfs 9p virtiofs""".split()


def test_what_people_use_stays_open():
    assert not set(KEPT) & set(mc.CLOSED)


@pytest.mark.parametrize("name, setting, without_it", [("line-disciplines", "dev.tty.ldisc_autoload = 0", 1), ("io-uring", "kernel.io_uring_disabled = 1", 0), ("address-layout", "vm.mmap_rnd_bits = 32", 28),
                                                          ("attach", "kernel.yama.ptrace_scope = 1", 0), ("packet-filters", "net.core.bpf_jit_harden = 1", 0)])
def test_what_else_a_program_without_root_does_not_get(name, setting, without_it):
    """One setting for each file, and the line that takes it back (D-221, D-222, D-244, D-270). An empty file does not: the initrd has a copy of the image's file and sets its value first."""
    text = (REPO / f"image/files/usr/lib/sysctl.d/60-tgos-{name}.conf").read_text()
    assert [line for line in text.splitlines() if line and not line.startswith("#")] == [setting] and f"/etc/sysctl.d/60-tgos-{name}.conf" in text
    assert f"`{setting.split(' = ')[0]} = {without_it}`" in text and "n empty file /etc" not in text.replace("\n# ", " ")


def test_no_card_obeys_a_redirect():
    """KI-317, D-270: `all` and `default` by their whole names, and each card by the pattern. For IPv6 `all` changes no card, and for IPv4 the card's own value counts beside it."""
    text = (REPO / "image/files/usr/lib/sysctl.d/60-tgos-redirects.conf").read_text()
    assert [line for line in text.splitlines() if line and not line.startswith("#")] == [f"net.{ip}.conf.{card}.accept_redirects = 0" for ip in ("ipv4", "ipv6") for card in ("all", "default", "*")]
    assert "/etc/sysctl.d/60-tgos-redirects.conf" in text and "restart systemd-sysctl" in text


def test_only_root_asks_the_image_mounter():
    """KI-264, D-236: systemd's socket is open to every program, and the drop-in's mode counts for it."""
    unit = "systemd/system/systemd-mountfsd.socket.d/50-tgos-root-only.conf"
    text = (REPO / "image/files/usr/lib" / unit).read_text()
    assert [line for line in text.splitlines() if line and not line.startswith("#")] == ["[Socket]", "SocketMode=0600"] and f"sudo touch /etc/{unit}" in text


TLS, PROTOCOLS, INDEX = "usr/lib/modprobe.d/tgos-closed-tls.conf", "usr/lib/modprobe.d/tgos-closed-protocols.conf", f"usr/lib/modules/{KVER}/modules."
TRAFFIC = "usr/lib/modprobe.d/tgos-closed-traffic-control.conf"
FAULTS = {
    "bonding is left open": (TLS, "blacklist bonding\n", "", "rtnl-link-bond makes the kernel load bonding, and with it bonding, tls"),
    "tls is left open": (TLS, "blacklist tls\n", "", "tcp-ulp-tls makes the kernel load tls"),
    "sctp_diag brings sctp": (PROTOCOLS, "blacklist sctp_diag\n", "", "net-pf-16-proto-4-type-2-132 makes the kernel load sctp_diag, and with it sctp, sctp_diag"),
    "kafs brings rxrpc": (PROTOCOLS, "blacklist kafs\n", "", "fs-afs makes the kernel load kafs, and with it kafs, rxrpc"),
    "a queue is left open": (TRAFFIC, "blacklist sch_qfq\n", "", "net-sch-qfq makes the kernel load sch_qfq"),
    "a part of an action is left open": (TRAFFIC, "blacklist act_meta_mark\n", "", "ife-meta-skbmark makes the kernel load act_meta_mark, and with it act_ife, act_meta_mark"),
    "a virtual switch is left open": (PROTOCOLS, "blacklist openvswitch\n", "", "net-pf-16-proto-16-family-ovs_flow makes the kernel load openvswitch"),
    "one of the firewall's parts is left open": ("usr/lib/modprobe.d/tgos-closed-firewall.conf", "blacklist nfnetlink_osf\n", "", "nfnetlink-subsys-5 makes the kernel load nfnetlink_osf"),
    "a module that the kernel asks for by its own name is closed by one line only": ("usr/lib/modprobe.d/tgos-closed-firewall.conf", "alias ip6t_hbh ip6t_hbh\n", "", "asks for ip6t_hbh makes the kernel load ip6t_hbh"),
    "ESP is left open": ("usr/lib/modprobe.d/tgos-closed-ipsec.conf", "blacklist esp4\n", "", "xfrm-type-2-50 makes the kernel load esp4"),
    "an empty file in /etc hides TGOS's": ("etc/modprobe.d/tgos-closed-tls.conf", "", "# empty\n", "rtnl-link-bond makes"),
    "the lines stand in a hidden file": ("usr/lib/modprobe.d/.x.conf", "", "blacklist wireguard\nsoftdep wireguard pre: tls\n", None),
    "a new alias of a driver": (INDEX + "alias", "alias net-pf-21 rds\n", "alias net-pf-21 rds\nalias net-pf-99 mlx5_core\n", "net-pf-99 makes the kernel load mlx5_core, and with it tls"),
    "an alias in modprobe.d": ("etc/modprobe.d/a.conf", "", "alias net-pf-98 mlx5_core\n", "net-pf-98 makes the kernel load mlx5_core, and with it tls"),
    "a softdep in modprobe.d": ("etc/modprobe.d/a.conf", "", "softdep wireguard pre: \\\n  tls post: nothing\n", "rtnl-link-wireguard makes the kernel load wireguard, and with it tls"),
    "a softdep of the kernel": (INDEX + "softdep", "softdep csiostor pre: cxgb4\n", "softdep wireguard pre: tls\n", "rtnl-link-wireguard makes the kernel load wireguard, and with it tls"),
    "an install line": ("etc/modprobe.d/a.conf", "", "install wireguard /sbin/modprobe -q tls; /sbin/modprobe --ignore-install wireguard\n", "cannot follow"),
    "an install line with -": ("etc/modprobe.d/a.conf", "", "install wireguard /sbin/modprobe af-key\n", "cannot follow"),
    "an install line of another module": ("etc/modprobe.d/a.conf", "", "install wireguard /sbin/modprobe fuse\n", None),
    "tls is built in": (INDEX + "builtin", "kernel/fs/ext4/ext4.ko\n", "kernel/fs/ext4/ext4.ko\nkernel/net/tls/tls.ko\n", "tls is built into the kernel"),
    "rds is gone": (INDEX + "dep", "kernel/net/rds/rds.ko:\n", "", "there is no module rds"),
    "a closed module by its name at the start, which systemd passes over": ("usr/lib/modules-load.d/x.conf", "", "# a comment\nbonding\n", None),
    "the virtual drives are left open": ("usr/lib/modprobe.d/tgos-closed-virtual-drives.conf", "blacklist vhba\n", "", "/etc/modules-load.d/vhba.conf asks for vhba at the start"),
    "root's way to the processor's registers is left open": ("usr/lib/modprobe.d/tgos-closed-hardware-access.conf", "blacklist ryzen_smu\n", "",
                                                            "/usr/lib/modules-load.d/ryzen_smu.conf asks for ryzen_smu at the start"),
    "the PC's sockets for virtual machines are left open": ("usr/lib/modprobe.d/tgos-closed-vm-sockets.conf", "blacklist vsock_loopback\n", "", "net-pf-40 makes the kernel load vsock_loopback"),
    "their list is left open": ("usr/lib/modprobe.d/tgos-closed-vm-sockets.conf", "blacklist vsock_diag\n", "", "net-pf-16-proto-4-type-40 makes the kernel load vsock_diag"),
    "a file system is left open": ("usr/lib/modprobe.d/tgos-closed-file-systems.conf", "blacklist nilfs2\n", "", "fs-nilfs2 makes the kernel load nilfs2"),
    "a cluster's lock manager comes with its file system": ("usr/lib/modprobe.d/tgos-closed-file-systems.conf", "blacklist gfs2\n", "", "fs-gfs2 makes the kernel load gfs2, and with it dlm, gfs2"),
    "brought at the start": ("etc/modules-load.d/x.conf", "", "mlx5-core\n", "/etc/modules-load.d/x.conf asks for mlx5-core at the start"),
    "brought at the start by the owner's own file": ("usr/local/lib/modules-load.d/x.conf", "", "mlx5_core\n", "/usr/local/lib/modules-load.d/x.conf asks for mlx5_core at the start"),
    "a unit loads one by its name": ("usr/lib/systemd/system/x.service", "", "[Service]\nExecStartPre=-/usr/sbin/modprobe -q \\\n  vhba\nExecStart=/usr/bin/x\n", "x.service loads vhba by name"),
    "a udev rule loads one by its name": ("etc/udev/rules.d/x.rules", "", """KERNEL=="x", RUN+="/bin/sh -c 'modprobe af-key; echo'"\n""", "x.rules loads af_key by name"),
    "a drop-in loads one by its file": ("etc/systemd/system/x.service.d/y.conf", "", "[Service]\nExecStart=insmod /usr/lib/modules/x/sctp.ko.xz\n", "y.conf loads sctp by name"),
    "a unit loads one as the kernel does": ("usr/lib/systemd/system/x.service", "", "[Unit]\nWants=modprobe@vhba.service\n[Service]\nExecStart=modprobe -abq vhba\nExecStop=modprobe -b vhba\n", None),
    "a unit speaks of one": ("usr/lib/systemd/system/x.service", "", "[Unit]\n# modprobe vhba\nDescription=minix\n[Service]\nExecStart=modprobe fuse; echo vhba\n", None),
    "something else at the start": ("etc/modules-load.d/x.conf", "", "; bonding\nwireguard\n", None),
}


@pytest.mark.parametrize("path, old, new, says", FAULTS.values(), ids=FAULTS)
def test_the_check_names_each_fault_and_nothing_harmless(path, old, new, says, image):
    (image / path).parent.mkdir(parents=True, exist_ok=True)
    edit(image / path, old, new)
    bad, _ = mc.judge(image)
    assert bad == [] if says is None else any(says in b for b in bad), bad
    r = subprocess.run([sys.executable, "-I", str(CHECK), "--root", str(image)], capture_output=True, text=True)
    assert r.returncode == (1 if says else 0) and (says or "no program can make the kernel load bonding, tls") in r.stderr + r.stdout


def test_no_kernel_is_no_pass(image):
    shutil.rmtree(image / "usr/lib/modules")
    assert mc.judge(image)[0] == ["no kernel with a modules.dep in /usr/lib/modules"]


def test_the_real_modprobe_is_asked_too(image, tmp_path, monkeypatch):
    (tmp_path / "bin").mkdir()
    tool = tmp_path / "bin/modprobe"
    tool.write_text(MODPROBE.format(python=sys.executable, folder=str(CHECK.parent), check=str(CHECK), root=str(image), kver=KVER))
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tool.parent}:{os.environ['PATH']}")
    assert mc.ask_modprobe(image) == []                                             # `alias tls tls` is no request of a program: root's `modprobe tls` works
    edit(image / TLS, "blacklist bonding\n", "")
    assert [b.rpartition("/")[2] for b in mc.ask_modprobe(image)] == ["bonding.ko` for a program", "tls.ko` for a program"]
    edit(image / PROTOCOLS, "blacklist kafs\n", "blacklist kafs\nblacklist wireguard\n")
    assert any("prove nothing" in b for b in mc.ask_modprobe(image))
    edit(image / PROTOCOLS, "blacklist wireguard\n", "")
    edit(image / "usr/lib/modprobe.d/tgos-closed-firewall.conf", "alias ipt_SYNPROXY ipt_SYNPROXY\n", "")
    assert any("ipt_SYNPROXY.ko` for a program" in b for b in mc.ask_modprobe(image))
    tool.write_text("#!/bin/sh\nexit 1\n")
    assert any("prove nothing" in b for b in mc.ask_modprobe(image))


def test_the_build_runs_the_check_on_the_whole_image():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.index("# --- 2. ") < build.index('bash "$inst" /') < build.index('\npython3 "$CTX/image/build/modules-check.py"\n') < build.index("# --- 7c. ")
    main = CHECK.read_text().split("def main()")[1]
    assert 'default=Path("/")' in main and "bad += ask_modprobe(a.root)" in main


def test_the_driver_that_hands_root_the_processors_registers_comes_by_no_hardware_either(image):
    """udev asks for ryzen_smu by the PCI numbers of AMD's processors, and obeys `blacklist` (D-243). Without the line it is named among the drivers of hardware that still come."""
    assert not any("ryzen_smu" in d for d in mc.judge(image)[1])
    (image / "usr/lib/modprobe.d/tgos-closed-hardware-access.conf").unlink()
    assert "ryzen_smu (ryzen_smu)" in mc.judge(image)[1]


def test_protected_gaming_mode_refuses_the_driver_by_its_own_name():
    words = [w for w in (REPO / "data/protected-kargs.conf").read_text().splitlines() if w.startswith("module_blacklist=")]
    assert words == ["module_blacklist=ryzen_smu"]


def test_a_second_word_of_that_name_in_the_images_parameters_stops_the_build(image):
    folder = image / "usr/lib/bootc/kargs.d"
    folder.mkdir(parents=True)
    (folder / "50-tgos.toml").write_text('kargs = ["lockdown=integrity", "module_blacklist=ryzen_smu"]\n')
    (folder / "10-base.toml").write_text('# module_blacklist=x would be another\nkargs = ["quiet rhgb modprobe.blacklist=nouveau"]\n')
    assert mc.judge(image)[0] == []
    (folder / "10-base.toml").write_text('kargs = ["quiet module-blacklist=nouveau"]\n')
    assert mc.judge(image)[0] == ["/usr/lib/bootc/kargs.d has module-blacklist=nouveau and module_blacklist=ryzen_smu; the kernel keeps only the last"]


@pytest.mark.parametrize("line, lost", [
    ("rw module_blacklist=ryzen_smu", None), ("rw module_blacklist=ryzen_smu module_blacklist=nouveau", "ryzen_smu"), ("rw module_blacklist=ryzen_smu module_blacklist=", "ryzen_smu"),
    ("rw module_blacklist=hid_sensor_hub module_blacklist=ryzen_smu", "hid_sensor_hub"), ("rw module_blacklist=a,ryzen_smu,b module-blacklist=b", "a, ryzen_smu"),
    ("rw module_blacklist=ryzen_smu module_blacklist=nouveau,ryzen_smu", None), ("rw module_blacklist=ryzen_smu module_blacklist=ryzen_smu", None),
    ("rw module_blacklist=ryzen_smu module_blacklist", None), ("rw module_blacklist=ryzen_smu module_blacklist=" + "x" * 1025, None), ("rw module_blacklist=ryzen_smu module_blacklist=" + "x" * 1024, "ryzen_smu"),
    ("rw module_blacklist=ryzen_smu -- module_blacklist=nouveau", None), ("rw modprobe.blacklist=nouveau module_blacklist=ryzen_smu modprobe.blacklist=hid_sensor_hub", None),
], ids=["TGOS's word", "a later word", "a later empty one", "an earlier word", "two lists", "both in the last", "twice the same", "a bare word", "too long for the kernel", "just not too long", "for init", "modprobe's words"])
def test_k6_says_when_a_later_word_takes_the_drivers_name_away(line, lost):
    """The kernel keeps the last module_blacklist= of its line (kernel/params.c, param_set_charp()); systemd reads them all. Nothing counts it: no check asks for the word."""
    found = cmdline.k6_findings(cmdline.parse(line))
    said = [t for t in found.advisory if "module_blacklist" in t]
    assert not any("module_blacklist" in t for t in found.gating)
    assert (len(said) == 1 and f"so it does not refuse {lost} - not counted" in said[0]) if lost else not said
