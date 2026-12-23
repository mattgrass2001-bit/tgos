"""tools/kernel-flaws.py: which published flaws a base's kernel still has, and in which part (E-541)."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("kernel_flaws", ROOT / "tools/kernel-flaws.py")
kf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kf)

V = "7.3.9-ogc1.1.fc45.x86_64"
CONFIG = """# CONFIG_X25 is not set
CONFIG_NET=y
CONFIG_INET_PSP=y
CONFIG_TLS=m
CONFIG_CAN=m
CONFIG_CAN_BCM=m
CONFIG_KVM=m
CONFIG_KVM_AMD=m
CONFIG_PPPOL2TP=m
CONFIG_L2TP=m
CONFIG_EXT4_FS=y
CONFIG_TUN=m
CONFIG_AMDGPU=m
CONFIG_AMDGPU_CIK=y
CONFIG_I915=m
CONFIG_NOUVEAU=m
CONFIG_USB4=m
CONFIG_IWLWIFI=m
CONFIG_IWLMVM=m
CONFIG_RST=m
CONFIG_PERF=y
CONFIG_NAME="tun"
CONFIG_WORDS="b"
"""
MAKE = {                                                                        # the forms that the kernel's own build files have
    "kernel": "obj-y = fork.o exit.o \\\n\tsched/ \\\n\nifdef CONFIG_PERF\nobj-y += events/\nendif\nifeq ($(CONFIG_NONE),y)\nobj-y += none.o\nelse ifneq ($(CONFIG_PERF),)\nobj-y += some.o\nelse\nobj-y += other.o\nendif\n",
    "kernel/sched": "obj-y += core.o\nobj-y += build_policy.o  # includes rt.o\n",
    "kernel/events": "obj-y := core.o\n",
    "lib": "lib-y := string.o\nobj-y += once.o a+b.o\nonce-y := once.o\nFROM := lost\nFROM ?= new\nSET ?= set\nobj-y += $(FROM).o $(SET).o\nifndef CONFIG_NONE\nobj-y += first.o\nelse ifdef CONFIG_NET\nobj-y += second.o\nelse\nobj-y += third.o\nendif\n"
           "ifneq ($(CONFIG_NONE),y)\nobj-y += neq.o\nendif\nifdef CONFIG_NONE\nifdef CONFIG_NET\nobj-y += inner.o\nendif\nobj-y += outer.o\nendif\nobj-m += multi.o\nmulti-m := part.o\nobj-$(CONFIG_NONE) += my-thing.o\nobj-y += $(SRCARCH).o\nobj-$(subst m,y,$(CONFIG_TLS)) += subst.o\nobj-$(CONFIG_NONE) += sub/given.o\n",
    "mm": "mmu-y := rmap.o fault.o\nobj-y := $(mmu-y) memory.o\nobj-$(CONFIG_HMM) += hmm.o\n",
    "net": "obj-$(CONFIG_NET) += core/ psp/ ipv4/\nobj-$(CONFIG_TLS) += tls/\nobj-$(CONFIG_CAN) += can/\nobj-$(CONFIG_X25) += x25/\nobj-$(subst m,y,$(CONFIG_L2TP)) += l2tp/\n",
    "net/core": "obj-y := sock.o\n",
    "net/psp": "obj-$(CONFIG_INET_PSP) += psp.o\npsp-y := psp_sock.o psp_main.o\n",
    "net/ipv4": "obj-y := tcp.o\n",
    "net/tls": "obj-$(CONFIG_TLS) += tls.o\ntls-y := tls_main.o tls_sw.o\ntls-$(CONFIG_TLS_TOE) += tls_toe.o\n",
    "net/can": "obj-$(CONFIG_CAN) += can.o\ncan-y := af_can.o\nobj-$(CONFIG_CAN_BCM) += can-bcm.o\ncan-bcm-y := bcm.o\n",
    "net/x25": "obj-$(CONFIG_X25) += x25.o\nx25-y := af_x25.o\n",
    "net/l2tp": "obj-$(subst y,$(CONFIG_L2TP),$(CONFIG_PPPOL2TP)) += l2tp_ppp.o\n",
    "fs": "obj-y := namei.o\nobj-$(CONFIG_EXT4_FS) += ext4/\n",
    "fs/ext4": "obj-$(CONFIG_EXT4_FS) += ext4.o\next4-objs := inode.o super.o\n",
    "drivers": "obj-y += gpu/ net/ platform/\nobj-${CONFIG_USB4} += thunderbolt/\n",
    "drivers/thunderbolt": "obj-${CONFIG_USB4} := thunderbolt.o\nthunderbolt-objs := nhi.o\n",
    "drivers/gpu": "obj-y += drm/\n",
    "drivers/gpu/drm": "obj-y += drm_gem.o\nobj-$(CONFIG_AMDGPU) += amd/amdgpu/\nobj-$(CONFIG_I915) += i915/\nobj-$(CONFIG_NOUVEAU) += nouveau/\nobj-$(CONFIG_ETNAVIV) += etnaviv/\n",
    "drivers/gpu/drm/etnaviv": "obj-$(CONFIG_ETNAVIV) += etnaviv.o\n",
    "drivers/gpu/drm/amd/amdgpu": "FULL = $(srctree)/$(src)/..\nAMDKFD_PATH := ../amdkfd\ninclude $(FULL)/amdkfd/Makefile\namdgpu-y := amdgpu_gem.o $(AMDKFD_FILES)\n"
                                  "CIK = cik\namdgpu-$(CONFIG_AMDGPU_CIK) += $(addsuffix .o,$(CIK)) $(patsubst %.c,%.o,vi.c)\nobj-$(CONFIG_AMDGPU) += amdgpu.o\n",
    "drivers/gpu/drm/amd/amdkfd": "AMDKFD_FILES := $(AMDKFD_PATH)/kfd_svm.o\n",
    "drivers/gpu/drm/i915": "obj-$(CONFIG_I915) += i915.o\ngem-y += gem/i915_gem_userptr.o\ni915-y += $(gem-y)\n",
    "drivers/net": "obj-$(CONFIG_TUN) += tun.o\nobj-y += wireless/\n",
    "drivers/net/wireless": "obj-$(CONFIG_IWLWIFI) += iwlwifi/\n",
    "drivers/net/wireless/iwlwifi": "obj-$(CONFIG_IWLWIFI) += iwlwifi.o\niwlwifi-objs += fw/dbg.o\nobj-$(CONFIG_IWLMVM) += mvm/\n",
    "drivers/net/wireless/iwlwifi/mvm": "obj-$(CONFIG_NONE) += d3/\nobj-$(CONFIG_IWLMVM) += iwlmvm.o\niwlmvm-y += tx.o\n",
    "drivers/platform": "target-$(CONFIG_RST) += rst.o\ntarget-$(CONFIG_VBTN) += vbtn.o\ndefine OBJ_TARGET\nintel-$(1)-y := $(1).o\nobj-$(2) += intel-$(1).o\nendef\n"
                        "$(foreach target, $(basename $(target-m)), $(eval $(call OBJ_TARGET,$(target),m)))\n\nrun:\n\t$(shell touch ran) endif\n",
    "arch/x86/kvm": "include $(srctree)/virt/kvm/Makefile.kvm\nobj-$(CONFIG_KVM) += kvm.o\nkvm-y += x86.o mmu/mmu.o\nobj-$(CONFIG_KVM_AMD) += kvm-amd.o\nkvm-amd-y := svm.o\n",
    "arch/x86/mm": "obj-y := fault.o\n",
    "arch/x86/um": "obj-y := user.o\n",
}
MODULES = ("net/tls/tls net/can/can net/can/can-bcm net/l2tp/l2tp_ppp drivers/net/tun drivers/gpu/drm/amd/amdgpu/amdgpu drivers/gpu/drm/i915/i915 drivers/gpu/drm/nouveau/nouveau drivers/gpu/drm/nouveau/ch7006 "
           "drivers/thunderbolt/thunderbolt drivers/net/wireless/iwlwifi/iwlwifi drivers/net/wireless/iwlwifi/mvm/iwlmvm drivers/platform/intel-rst arch/x86/kvm/kvm arch/x86/kvm/kvm-amd").split()

NEEDS = {"net/can/can-bcm": " kernel/net/can/can.ko.xz", "drivers/net/tun": " kernel/net/l2tp/l2tp_ppp.ko.xz kernel/net/tls/tls.ko.xz", "drivers/platform/intel-rst": " kernel/net/tls/tls.ko.xz"}


@pytest.fixture
def base(tmp_path):
    root = tmp_path / "root"
    for folder, text in MAKE.items():
        d = root / "usr/src/kernels" / V / folder
        d.mkdir(parents=True)
        (d / "Makefile").write_text(text)
    d = root / "usr/src/kernels" / V / "virt/kvm"
    d.mkdir(parents=True)
    (d / "Makefile.kvm").write_text("KVM ?= ../../../virt/kvm\nkvm-y := $(KVM)/kvm_main.o\n")
    d = root / "usr/lib/modules" / V
    d.mkdir(parents=True)
    (d / "config").write_text(CONFIG)
    (d / "modules.dep").write_text("".join(f"kernel/{m}.ko.xz:{NEEDS.get(m, '')}\n" for m in MODULES) + "extra/wl/wl.ko.xz:\n")
    (root / "usr/lib/modprobe.d").mkdir(parents=True)
    return root


def parts(base, *closed):
    return kf.Parts(base / "usr/src/kernels" / V, base / "usr/lib/modules" / V, set(closed))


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


def test_a_record_that_speaks_only_of_commits_says_nothing(base, tmp_path):
    r = record(["mm/a.c"], ranges("7.4"))
    r["containers"]["cna"]["affected"].pop()
    assert kf.affected(r, (7, 3, 9)) is None
    assert kf.flaws(records(tmp_path, CVE_2026_1=r), (7, 3, 9), parts(base)) == ([], 1, 1)


def test_one_affected_entry_is_enough():
    r = record(["mm/a.c"], ranges("7.4"))
    r["containers"]["cna"]["affected"].append({"defaultStatus": "unaffected", "versions": [{"version": "5.1", "status": "affected"}]})
    assert kf.affected(r, (7, 3, 9)) is True


@pytest.mark.parametrize("versions, default, says", [
    ([{"version": "7.3.9", "status": "affected"}], "unaffected", True), ([{"version": "7.3.8", "status": "affected"}], "unaffected", False), ([{"version": "7.3", "status": "affected"}], "unaffected", False),
    ([{"version": "7.3.9", "status": "unaffected"}], "affected", False),
    ([{"version": "7.3", "lessThan": "*", "status": "affected", "versionType": "semver"}], "unaffected", True), ([{"version": "7.3", "lessThanOrEqual": "7.3.9", "status": "affected", "versionType": "semver"}], "unaffected", True),
    ([{"version": "7.3", "lessThanOrEqual": "7.3.8", "status": "affected", "versionType": "semver"}], "unaffected", False), ([{"version": "5.1", "status": "affected"}], None, False),
])
def test_other_forms_of_versions(versions, default, says):
    r = record(["mm/a.c"], versions, default=default)
    if default is None:
        del r["containers"]["cna"]["affected"][1]["defaultStatus"]                      # then it is unknown, by the rules of the records
    assert kf.affected(r, (7, 3, 9)) is says


def test_the_status_unknown_is_not_affected():
    assert kf.affected(record(["mm/a.c"], ranges("7.4"), default="unknown"), (7, 3, 9)) is False


@pytest.mark.parametrize("text, is_", [("7.3.9-ogc1.1.fc45.x86_64", (7, 3, 9)), ("6.18.69", (6, 18, 69))])
def test_the_number_of_a_kernel(text, is_):
    assert kf.number(text) == is_


@pytest.mark.parametrize("text", ["fc45", "7.4.0-0.rc3.260.fc46.x86_64", "7.4-rc3"])
def test_a_name_without_a_finished_version_is_refused(text):
    with pytest.raises(ValueError):
        kf.number(text)


@pytest.mark.parametrize("file, state, names", [
    ("kernel/fork.c", "built in", ""), ("kernel/sched/core.c", "built in", ""), ("kernel/events/core.c", "built in", ""), ("kernel/some.c", "built in", ""), ("kernel/none.c", "not built", ""), ("kernel/other.c", "not built", ""),
    ("kernel/sched/rt.c", "unclear", "the kernel itself"),                              # another file includes it
    ("lib/string.c", "built in", ""), ("lib/once.c", "built in", ""), ("lib/lost.c", "built in", ""), ("lib/new.c", "unclear", "multi itself"), ("lib/set.c", "built in", ""), ("lib/first.c", "built in", ""), ("lib/second.c", "not built", ""),
    ("lib/third.c", "not built", ""), ("lib/neq.c", "built in", ""), ("lib/x86.c", "built in", ""), ("lib/subst.c", "built in", ""), ("lib/sub/given.c", "not built", ""), ("lib/sub/other.c", "unclear", ""), ("lib/inner.c", "not built", ""), ("lib/outer.c", "not built", ""), ("lib/part.c", "a module", "multi"), ("lib/thing.c", "unclear", "multi itself"),
    ("drivers/net/wireless/iwlwifi/mvm/d3/wow.c", "not built", ""),                      # the build file above names the folder, and leaves it out
    ("mm/rmap.c", "built in", ""), ("mm/hmm.c", "not built", ""), ("fs/namei.c", "built in", ""), ("fs/ext4/inode.c", "built in", ""),
    ("net/psp/psp_sock.c", "built in", ""), ("net/ipv4/tcp.c", "built in", ""), ("net/tls/tls_sw.c", "a module", "tls"), ("net/tls/tls_toe.c", "not built", ""), ("net/tls/trace.c", "unclear", "tls"),
    ("net/can/af_can.c", "a module", "can"), ("net/can/bcm.c", "a module", "can_bcm"), ("net/can/new.c", "unclear", "can can_bcm"), ("net/x25/af_x25.c", "not built", ""), ("net/l2tp/l2tp_ppp.c", "a module", "l2tp_ppp"),
    ("drivers/gpu/drm/drm_gem.c", "built in", ""), ("drivers/gpu/drm/amd/amdgpu/amdgpu_gem.c", "a module", "amdgpu"), ("drivers/gpu/drm/amd/amdkfd/kfd_svm.c", "a module", "amdgpu"),
    ("drivers/gpu/drm/amd/amdgpu/cik.c", "a module", "amdgpu"), ("drivers/gpu/drm/amd/amdgpu/vi.c", "a module", "amdgpu"), ("drivers/gpu/drm/i915/gem/i915_gem_userptr.c", "a module", "i915"),
    ("drivers/gpu/drm/nouveau/nvkm/core/gpuobj.c", "a module", "ch7006 nouveau"),       # its build file is not in kernel-devel
    ("drivers/gpu/drm/etnaviv/etnaviv_gem.c", "unclear", ""), ("drivers/gpu/drm/etnaviv/etnaviv.c", "not built", ""), ("drivers/gpu/drm/v3d/v3d_gem.c", "unclear", ""),
    ("drivers/net/tun.c", "a module", "tun"), ("drivers/net/wireless/iwlwifi/fw/dbg.c", "a module", "iwlwifi"), ("drivers/net/wireless/iwlwifi/mvm/tx.c", "a module", "iwlmvm"), ("drivers/thunderbolt/nhi.c", "a module", "thunderbolt"),
    ("drivers/platform/rst.c", "a module", "intel_rst"), ("drivers/platform/vbtn.c", "not built", ""),
    ("arch/x86/kvm/mmu/mmu.c", "a module", "kvm"), ("arch/x86/kvm/svm.c", "a module", "kvm_amd"), ("virt/kvm/kvm_main.c", "a module", "kvm"), ("arch/x86/mm/fault.c", "built in", ""), ("arch/x86/um/user.c", "not built", ""),
    ("arch/arm64/mm/fault.c", "not built", ""), ("arch/arm64/boot/dts/a.dts", "not built", ""),
])
def test_the_part_of_a_file(base, file, state, names):
    assert parts(base).part(file) == (state, {"the kernel itself" if n == "itself" else n for n in names.replace("the kernel ", "").split()})


def test_only_the_modules_whose_build_file_is_missing_are_found_by_their_folder(base):
    assert parts(base).lost == {"drivers/gpu/drm/nouveau": {"nouveau", "ch7006"}}


def test_the_build_files_are_only_read(base, monkeypatch):
    monkeypatch.chdir(base)
    parts(base)
    assert not list(base.rglob("ran"))


def test_a_base_without_the_build_files_is_refused(base):
    (base / "usr/src/kernels" / V / "kernel/Makefile").unlink()
    with pytest.raises(ValueError, match="build files"):
        parts(base)


def test_closed_modules(base, tmp_path):
    d = tmp_path / "modprobe.d"
    d.mkdir()
    (d / "a.conf").write_text("# blacklist tun\nblacklist can-bcm\n  blacklist tls\ninstall iwlwifi /bin/false\n")
    (d / "a.txt").write_text("blacklist can\n")
    (tmp_path / "second").mkdir()
    (tmp_path / "second/b.conf").write_text("blacklist nouveau\nblacklist ext4\n")
    closed = kf.closed_modules([d, tmp_path / "second", tmp_path / "none"])
    assert closed == {"can_bcm", "tls", "nouveau", "ext4"}
    p = parts(base, *closed)
    assert p.part("net/tls/tls_sw.c") == ("closed", {"tls"}) and p.part("net/can/bcm.c") == ("closed", {"can_bcm"}) and p.part("net/can/af_can.c") == ("a module", {"can"})
    assert p.part("drivers/gpu/drm/nouveau/a.c") == ("a module", {"ch7006"})
    assert p.part("fs/ext4/inode.c")[0] == "built in"                                   # such a line closes no part that is built in
    assert p.part("net/tls/trace.c")[0] == "unclear"


def test_a_closed_module_that_an_open_one_needs_says_so(base):
    assert parts(base, "tls").of_flaw(["net/tls/tls_sw.c"]) == ("closed", "tls, needed by intel_rst, tun")
    assert parts(base, "tls", "tun").of_flaw(["net/tls/tls_sw.c"]) == ("closed", "tls, needed by intel_rst")
    assert parts(base, "tls", "tun", "intel_rst").of_flaw(["net/tls/tls_sw.c"]) == ("closed", "tls")
    assert parts(base, "tun").of_flaw(["net/tls/tls_sw.c"]) == ("a module", "tls")


def test_the_most_open_file_counts_and_headers_only_when_alone(base):
    p = parts(base, "tls")
    assert p.of_flaw(["net/tls/tls_sw.c", "net/ipv4/tcp.c"]) == ("built in", "")
    assert p.of_flaw(["net/can/bcm.c", "net/ipv4/tcp.c"]) == ("built in", "can_bcm")
    p.built["net/can/bcm"].add(("y", "bcm"))
    p.built["net/tls/tls_sw"].add(("y", "tls_sw"))
    assert p.part("net/can/bcm.c") == ("built in", {"can_bcm"}) and p.part("net/tls/tls_sw.c") == ("built in", set())      # one file in both, and a module that is closed
    p = parts(base, "tls")
    assert p.of_flaw(["net/tls/tls_sw.c", "kernel/sched/rt.c"]) == ("unclear", "the kernel itself")
    assert p.of_flaw(["net/x25/af_x25.c", "net/tls/tls_sw.c"]) == ("closed", "tls, needed by intel_rst, tun")
    assert p.of_flaw(["net/x25/af_x25.c", "mm/hmm.c"]) == ("not built", "")
    assert p.of_flaw(["include/net/tls.h", "net/tls/tls_sw.c", "tools/testing/selftests/net/tls.c", "Documentation/tls.rst"]) == ("closed", "tls, needed by intel_rst, tun")
    assert p.of_flaw(["include/net/tls.h", "net/tls/tls_sw.c"]) == ("closed", "tls, needed by intel_rst, tun")
    assert p.of_flaw(["include/net/tcp.h"]) == ("unclear", "only include/net/tcp.h")
    assert p.of_flaw([]) == ("unclear", "only the title is known")


@pytest.mark.parametrize("files, is_", [(["net/ipv4/tcp.c"], 0), (["drivers/gpu/drm/xe/xe_vm.c"], 0), (["net/bluetooth/smp.c"], 1), (["drivers/usb/core/hub.c", "kernel/a.c"], 1), (["drivers/net/tun.c"], 0), (["drivers/net/macvlan.c"], 0), (["drivers/net/bonding/bond_main.c"], 0), (["virt/kvm/kvm_main.c"], 0), (["include/linux/a.h", "drivers/hwmon/a.c"], 2), (["include/net/bluetooth/l2cap.h", "net/bluetooth/smp.c"], 1), (["net/ipv4/tcp.c", "drivers/usb/core/hub.h"], 0),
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
                   CVE_2026_4=record(["net/x25/af_x25.c"], ranges("7.3.10", "7.4"), "x25: a write"),
                   CVE_2026_5=record(["kernel/exit.c"], ranges("7.3.9", "7.4"), "exit: repaired"))


def test_what_it_prints(base, four, tmp_path, capsys):
    d = tmp_path / "modprobe.d"
    d.mkdir()
    (d / "a.conf").write_text("blacklist tls\n")
    code, out, _ = run(capsys, "--records", four, "--base", base, "--closed", d, "--other", "7.3.10")
    assert code == 0
    assert out.startswith("Linux 7.3.9 has 4 published flaws, by 5 records of the kernel project: 1 built in, 1 a module, 0 unclear, 1 closed, 1 not built\n"
                          "3 of them are not in 7.3.10, 1 of those in parts that this kernel has")
    assert "\n== programs: 2\nCVE-2026-3  [built in]  fork: a leak  (in 7.3.10 too)\nCVE-2026-2  [tun]  tun: a read  (not in 7.3.10)\n" in out
    assert "tls: a loop" not in out and "x25" not in out and "exit" not in out
    out = run(capsys, "--records", four, "--base", base, "--closed", d, "--all")[1]
    assert "[closed: tls, needed by intel_rst, tun]  tls: a loop\n" in out and "[not built]  x25: a write\n" in out and "7.3.10" not in out
    (base / "usr/lib/modprobe.d/b.conf").write_text("blacklist tun\n")
    assert "0 a module, 0 unclear, 2 closed" in run(capsys, "--records", four, "--base", base, "--closed", d)[1]


def test_the_order_and_a_long_list_of_parts(base, tmp_path, capsys):
    both = records(tmp_path, CVE_2026_1=record(["net/can/bcm.c"], ranges("7.4"), "a"), CVE_2026_2=record(["net/ipv4/tcp.c", "drivers/net/tun.c"], ranges("7.4"), "b"), CVE_2026_3=record(["kernel/sched/rt.c"], ranges("7.4"), "c"))
    out = run(capsys, "--records", both, "--base", base)[1]
    assert re.findall(r"^CVE\S+  .*", out, re.M) == ["CVE-2026-2  [built in: tun]  b", "CVE-2026-1  [can_bcm]  a", "CVE-2026-3  [unclear: the kernel itself]  c"]
    p = parts(base)
    for n in range(12):
        p.built[f"net/can/m{n:02}"] = {("m", f"m{n:02}")}
    assert p.of_flaw(["net/can/new.c"]) == ("unclear", "can, can_bcm, m00, m01, m02, m03, m04, m05, 6 more")


def test_records_of_every_year_are_read(base, four, capsys):
    d = four / "cve/published/2019"
    d.mkdir()
    (d / "CVE-2019-7.json").write_text(json.dumps(record(["kernel/fork.c"], ranges("7.4"), "fork: old")))
    assert "CVE-2019-7  [built in]  fork: old\n" in run(capsys, "--records", four, "--base", base)[1]


def test_another_version_with_the_same_parts(base, four, capsys):
    out = run(capsys, "--records", four, "--base", base, "--version", "7.3.8")[1]
    assert out.startswith("Linux 7.3.8 has 5 published flaws") and "[built in]  exit: repaired\n" in out


def test_without_records_or_a_kernel_it_says_so(base, four, tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    code, out, err = run(capsys, "--records", tmp_path / "empty", "--base", base)
    assert (code, out) == (2, "") and "has no records" in err
    assert run(capsys, "--records", four, "--base", tmp_path)[0] == 2
    assert run(capsys, "--records", four, "--base", base, "--other", "new")[0] == 2
    (base / "usr/lib/modules/7.3.8").mkdir()
    (base / "usr/lib/modules/7.3.8/modules.dep").write_text("")
    code, _, err = run(capsys, "--records", four, "--base", base)
    assert code == 2 and "2 kernels" in err
