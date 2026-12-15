import sys
sys.path.insert(0, "tests")
from test_cmdline_semantics import appraise, grub_cmdline, STOCK_ARGV, PROTECTED, without
from tgos.policy import cmdline as kcmd
UNMARKED = STOCK_ARGV + without("tgos.mode")

cases = {
 "tab before module option after --": ["--", "x=1\tvfio.enable_unsafe_noiommu_mode=1"],
 "tab, alias, before --": ["x=1\tchar-major-10-196.enable_unsafe_noiommu_mode=1"],
 "vtab after --": ["--", "x=1\x0bkvm.nx_huge_pages=off"],
 "CR after --": ["--", "a.b.c\rkvm_intel.vmentry_l1d_flush=never"],
 "NBSP after second --": ["--", "--", "x rd.break"],
 "NBSP after second -- rd.shell": ["--", "--", "x rd.shell"],
 "control: plain after --": ["--", "vfio.enable_unsafe_noiommu_mode=1"],
}
for name, tail in cases.items():
    for mode in ("remote", "local"):
        mb, c, v = appraise(UNMARKED + tail, mode)
        print(f"{name!r:45} {mode:6} K-6={c['K-6'].status:5} verdict={v['state']}")
    cmd = mb.kernel_cmdline
    print("   kmod:", kcmd.kmod_kcmdline(cmd.proc.decode('latin-1'))[-2:], " init_args:", cmd.init_args[:4])
