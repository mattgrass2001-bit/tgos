import sys
sys.path.insert(0, "tests")
from test_cmdline_semantics import appraise, grub_cmdline, STOCK_ARGV, PROTECTED, without
from tgos.policy import cmdline as kcmd
UNMARKED = STOCK_ARGV + without("tgos.mode")
NBSP = "\xc2\xa0"   # U+00A0 as UTF-8, one char per byte (log_for() encodes latin-1)
cases = {
 "tab, alias, before --": ["x=1\tchar-major-10-196.enable_unsafe_noiommu_mode=1"],
 "NBSP after second --": ["--", "--", "x" + NBSP + "rd.break"],
 "NBSP after second -- rd.shell": ["--", "--", "x" + NBSP + "rd.shell"],
}
for name, tail in cases.items():
    for mode in ("remote", "local"):
        mb, c, v = appraise(UNMARKED + tail, mode)
        print(f"{name!r:45} {mode:6} K-6={c['K-6'].status:5} verdict={v['state']} failing={v['failing']} unverified={v.get('unverified')}")
    cmd = mb.kernel_cmdline
    print("   malformed:", cmd.malformed, "init_args:", cmd.init_args, "dashes:", cmd.dashes)
    print("   dracut port tail:", kcmd.dracut_getarg_split(cmd.proc.decode('latin-1'))[-3:])
