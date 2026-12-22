"""tools/kernel-flaws.py: which published flaws a base's kernel still has, and in which part (E-541)."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("kernel_flaws", ROOT / "tools/kernel-flaws.py")
kf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kf)

BUILTIN = "crypto/aes fs/ext4/ext4 mm/zsmalloc mm/hwpoison-inject drivers/firmware/efi/efivars".split()
MODULES = ("drivers/gpu/drm/amd/amdgpu/amdgpu drivers/gpu/drm/i915/i915 drivers/gpu/drm/i915/kvmgt drivers/gpu/drm/nouveau/nouveau drivers/gpu/drm/xe/xe net/tls/tls net/can/can net/can/can-bcm net/can/can-raw "
           "net/can/can-gw net/can/j1939/can-j1939 net/ipv4/ipip net/ipv4/ah4 net/ipv4/esp4 net/ipv4/netfilter/ip_tables sound/core/snd-pcm sound/core/seq/snd-seq arch/x86/kvm/kvm arch/x86/kvm/kvm-amd drivers/net/tun "
           "drivers/net/wireless/ath/ath11k/ath11k drivers/net/ethernet/realtek/r8169 drivers/net/ethernet/intel/igc/igc fs/btrfs/tests/btrfs-test "
           "drivers/net/ethernet/amd/pcnet32 drivers/net/usb/r8152 fs/xfs/xfs fs/fuse/fuse").split()


@pytest.fixture
def kernel(tmp_path):
    d = tmp_path / "root/usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64"
    d.mkdir(parents=True)
    (d / "modules.builtin").write_text("".join(f"kernel/{m}.ko\n" for m in BUILTIN))
    (d / "modules.dep").write_text("".join(f"kernel/{m}.ko.xz: kernel/net/tls/tls.ko.xz\n" for m in MODULES))
    return d


def ranges(*fixed, first="0", status="affected"):
    """A record's versions as the kernel project writes them: broken since `first`, repaired in each of `fixed`, the last of them in mainline."""
    out = [{"version": first, "status": "affected"}, {"version": "0", "lessThan": first, "status": "unaffected", "versionType": "semver"}] if first != "0" else []
    for v in fixed[:-1]:
        out.append({"version": v, "lessThanOrEqual": v.rsplit(".", 1)[0] + ".*", "status": "unaffected", "versionType": "semver"})
    return [*out, {"version": fixed[-1], "lessThanOrEqual": "*", "status": "unaffected", "versionType": "original_commit_for_fix"}]


def record(files, versions, title="x: a flaw", default="affected"):
    commits = {"defaultStatus": "unaffected", "programFiles": files, "versions": [{"version": "1da1", "lessThan": "ffff", "status": "affected", "versionType": "git"}]}
    return {"containers": {"cna": {"title": title, "affected": [commits, {"defaultStatus": default, "programFiles": files, "versions": versions}]}}}


def records(folder, **which):
    d = folder / "vulns/cve/published/2026"
    d.mkdir(parents=True)
    for name, r in which.items():
        (d / f"{name.replace('_', '-')}.json").write_text(json.dumps(r))
    return folder / "vulns"


@pytest.mark.parametrize("version, says", [("7.3.9", True), ("7.3.10", False), ("7.3.11", False), ("7.3", True), ("7.4", False), ("7.4.2", False), ("6.18.68", True), ("6.18.69", False), ("6.18.70", False), ("6.19.3", True),
                                           ("5.12.9", False), ("5.13", True), ("5.13.1", True)])
def test_a_version_is_affected_from_the_fault_to_the_repair_of_its_own_series(version, says):
    assert kf.affected(record(["net/ipv6/seg6_local.c"], ranges("6.18.69", "7.3.10", "7.4", first="5.13")), kf.number(version)) is says


def test_a_record_that_speaks_only_of_commits_says_nothing(kernel, tmp_path):
    r = record(["mm/a.c"], ranges("7.4"))
    r["containers"]["cna"]["affected"].pop()
    assert kf.affected(r, (7, 3, 9)) is None
    found, silent = kf.flaws(records(tmp_path, CVE_2026_1=r), (7, 3, 9), kf.Parts(kernel))
    assert (found, silent) == ([], 1)


def test_one_affected_entry_is_enough():
    r = record(["mm/a.c"], ranges("7.4"))
    r["containers"]["cna"]["affected"].append({"defaultStatus": "unaffected", "versions": [{"version": "5.1", "status": "affected"}]})
    assert kf.affected(r, (7, 3, 9)) is True


def test_the_status_unknown_is_not_affected():
    assert kf.affected(record(["mm/a.c"], ranges("7.4"), default="unknown"), (7, 3, 9)) is False


@pytest.mark.parametrize("text, is_", [("7.3.9-ogc1.1.fc45.x86_64", (7, 3, 9)), ("7.4-rc3", (7, 4)), ("6.18.69", (6, 18, 69))])
def test_the_number_of_a_kernel(text, is_):
    assert kf.number(text) == is_


def test_a_name_without_a_number_is_refused():
    with pytest.raises(ValueError):
        kf.number("fc45")


@pytest.mark.parametrize("file, is_", [
    ("drivers/gpu/drm/amd/amdgpu/amdgpu_gem.c", ("a module", "amdgpu")),
    ("drivers/gpu/drm/amd/amdkfd/kfd_svm.c", ("a module", "amdgpu")),                  # a folder without a module of its own, in one driver's folder
    ("drivers/gpu/drm/i915/gem/i915_gem_userptr.c", ("a module", "i915, kvmgt")),
    ("drivers/gpu/drm/etnaviv/etnaviv_gem.c", ("not built", "drivers/gpu/drm/etnaviv")),
    ("drivers/gpu/drm/drm_gem.c", ("built in", "the kernel itself")),
    ("drivers/net/tun.c", ("a module", "tun")),
    ("drivers/net/wireless/ath/ath11k/mac.c", ("a module", "ath11k")),
    ("drivers/net/ethernet/freescale/dpaa2/dpaa2-eth.c", ("not built", "drivers/net/ethernet/freescale/dpaa2")),
    ("drivers/net/hippi/rrunner.c", ("not built", "drivers/net/hippi")),                 # drivers/net only gathers drivers, although tun lies in it
    ("net/tls/tls_sw.c", ("a module", "tls")),
    ("net/can/bcm.c", ("a module", "can_bcm")),
    ("net/can/af_can.c", ("unclear", "one of 4 modules in net/can")),
    ("net/ipv4/tcp_input.c", ("built in", "the kernel itself")),
    ("net/ipv4/ipip.c", ("a module", "ipip")),
    ("net/ipv4/netfilter/ip_tables.c", ("a module", "ip_tables")),
    ("mm/rmap.c", ("built in", "the kernel itself")),
    ("mm/zsmalloc.c", ("built in", "zsmalloc")),
    ("kernel/events/core.c", ("built in", "the kernel itself")),
    ("security/selinux/ss/services.c", ("built in", "the kernel itself")),
    ("sound/core/seq/seq_timer.c", ("a module", "snd_seq")),
    ("sound/core/memalloc.c", ("built in", "the kernel itself")),
    ("arch/x86/kvm/mmu/mmu.c", ("a module", "kvm, kvm_amd")),
    ("arch/x86/mm/fault.c", ("built in", "the kernel itself")),
    ("arch/arm64/crypto/aes.S", ("not built", "arch/arm64/crypto")),
    ("fs/ext4/inode.c", ("built in", "ext4")),
    ("fs/namei.c", ("built in", "the kernel itself")),
    ("fs/btrfs/disk-io.c", ("not built", "fs/btrfs")),                                 # only the test module is there
    ("fs/ntfs3/index.c", ("not built", "fs/ntfs3")),
])
def test_the_part_of_a_file(kernel, file, is_):
    assert kf.Parts(kernel).part(file) == is_


def test_closed_modules(kernel, tmp_path):
    d = tmp_path / "modprobe.d"
    d.mkdir()
    (d / "a.conf").write_text("# blacklist tun\nblacklist can-bcm\n  blacklist tls\ninstall ath11k /bin/false\n")
    (d / "a.txt").write_text("blacklist ipip\n")
    closed = kf.closed_modules([d])
    assert closed == {"can_bcm", "tls"}
    parts = kf.Parts(kernel, closed)
    assert parts.part("net/tls/tls_sw.c") == ("closed", "tls") and parts.part("net/can/bcm.c") == ("closed", "can_bcm")
    assert parts.part("net/can/af_can.c")[0] == "unclear" and parts.part("net/ipv4/ipip.c")[0] == "a module"
    assert kf.Parts(kernel, {"kvm"}).part("arch/x86/kvm/x86.c") == ("a module", "kvm_amd")


def test_the_worst_file_counts_and_headers_only_when_alone(kernel):
    parts = kf.Parts(kernel, {"tls"})
    assert parts.of_flaw(["net/tls/tls_sw.c", "net/ipv4/tcp.c"]) == ("built in", "the kernel itself")
    assert parts.of_flaw(["include/net/tls.h", "net/tls/tls_sw.c", "tools/testing/selftests/net/tls.c"]) == ("closed", "tls")
    assert parts.of_flaw(["include/net/tcp.h"]) == ("built in", "the kernel itself")
    assert parts.of_flaw([])[0] == "unclear"


@pytest.mark.parametrize("files, is_", [(["net/ipv4/tcp.c"], 0), (["drivers/gpu/drm/xe/xe_vm.c"], 0), (["net/bluetooth/smp.c"], 1), (["drivers/usb/core/hub.c", "kernel/a.c"], 1), (["drivers/net/tun.c"], 0),
                                        (["drivers/net/ethernet/realtek/r8169_main.c"], 2), (["drivers/hwmon/a.c"], 2)])
def test_groups(files, is_):
    assert kf.group(files) == kf.GROUPS[is_]


def run(capsys, *argv):
    code = kf.main([str(a) for a in argv])
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture
def four(tmp_path):
    return records(tmp_path, CVE_2026_1=record(["net/tls/tls_sw.c"], ranges("7.3.10", "7.4"), "tls: a loop"),
                   CVE_2026_2=record(["drivers/net/tun.c"], ranges("7.3.10", "7.4"), "tun: a read"),
                   CVE_2026_3=record(["kernel/fork.c"], ranges("7.4"), "fork: a leak"),
                   CVE_2026_4=record(["fs/ntfs3/index.c"], ranges("7.3.10", "7.4"), "ntfs3: a write"),
                   CVE_2026_5=record(["kernel/exit.c"], ranges("7.3.9", "7.4"), "exit: repaired"))


def test_what_it_prints(kernel, four, tmp_path, capsys):
    d = tmp_path / "modprobe.d"
    d.mkdir()
    (d / "a.conf").write_text("blacklist tls\n")
    code, out, _ = run(capsys, "--records", four, "--kernel", kernel, "--closed", d, "--other", "7.3.10")
    assert code == 0
    assert out.startswith("Linux 7.3.9 has 4 published flaws by the kernel's records: 1 built in, 1 a module, 0 unclear, 1 closed, 1 not built\n3 of them are not in 7.3.10, 1 of those in parts that this kernel has")
    assert "\n== programs: 2\nCVE-2026-3  [built in]  fork: a leak  (in 7.3.10 too)\nCVE-2026-2  [tun]  tun: a read  (not in 7.3.10)\n" in out
    assert "tls: a loop" not in out and "ntfs3" not in out and "exit" not in out
    out = run(capsys, "--records", four, "--kernel", kernel, "--closed", d, "--all")[1]
    assert "[closed: tls]  tls: a loop\n" in out and "[not built: fs/ntfs3]  ntfs3: a write\n" in out and "7.3.10" not in out


def test_another_version_with_the_same_parts(kernel, four, capsys):
    out = run(capsys, "--records", four, "--kernel", kernel, "--version", "7.3.8")[1]
    assert out.startswith("Linux 7.3.8 has 5 published flaws") and "[built in]  exit: repaired\n" in out


def test_without_records_or_a_kernel_it_says_so(kernel, four, tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    code, out, err = run(capsys, "--records", tmp_path / "empty", "--kernel", kernel)
    assert (code, out) == (2, "") and "has no records" in err
    assert run(capsys, "--records", four, "--kernel", kernel.parent / "7.3.8")[0] == 2
    assert run(capsys, "--records", four, "--kernel", tmp_path)[0] == 2
    assert run(capsys, "--records", four, "--kernel", kernel, "--other", "new")[0] == 2
