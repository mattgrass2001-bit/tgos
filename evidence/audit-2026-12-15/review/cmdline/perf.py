"""Time K-6 (parse + k6_findings) on crafted lines of LINE_LIMIT bytes, old (e091fe0) vs new, and at 2x/4x the
length (the readers are given the text directly) to see the growth."""
import importlib.util, sys, time
from tgos.policy import cmdline as new
spec = importlib.util.spec_from_file_location("cmdline_old", "evidence/audit-2026-12-15/review/cmdline/old/cmdline_old.py")
old = importlib.util.module_from_spec(spec); sys.modules["cmdline_old"] = old; spec.loader.exec_module(old)
N = new.LINE_LIMIT
shapes = {
    "quotes": '"', "squotes": "'", "q-space": '" ', "sq-space": "' ", "bs": "\\", "dotted": "a.b=", "dotflag": "a.b ",
    "kmodq": '"a.b=1 ', "kmodvq": 'a.b="', "brackets": "[", "brk-mod": "a[.b=1 ", "eq": "=", "dashes": "-- ",
    "tabs": "a.b=1\t", "nbsp": "x\xc2\xa0", "mixed": "a'b\"c d.e=\"f ",
}
def t(mod, line, reps=1):
    t0 = time.perf_counter()
    for _ in range(reps):
        mod.k6_findings(mod.parse(line))
    return (time.perf_counter() - t0) / reps
worst = 0
for name, unit in shapes.items():
    line = (unit * (N // len(unit) + 1))[: N - 16]
    to, tn = t(old, line), t(new, line)
    # growth of the readers alone, on 1x, 2x, 4x the text
    g = []
    for k in (1, 2, 4):
        s = "BOOT_IMAGE=" + (unit * (k * N // len(unit) + 1))[: k * N]
        t0 = time.perf_counter()
        new.systemd_split(s); new.systemd_split(s, retain_escape=False); new.dracut_getarg_split(s); new.shell_split(s)
        for _, m, text in new._kmod_kcmdline(s):
            new.parse_args(text)
        g.append(time.perf_counter() - t0)
    worst = max(worst, tn)
    print(f"{name:9} old {to*1000:7.1f} ms  new {tn*1000:7.1f} ms   readers 1x/2x/4x: " + " / ".join(f"{x*1000:.1f}" for x in g) + " ms")
print(f"worst new: {worst*1000:.1f} ms")
