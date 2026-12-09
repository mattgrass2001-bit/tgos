"""Skeptic (diff4b-system), S4B-1 step 6b: the second quadratic expression round 4b added, in isolation. K-4's remediation (checks.py, "K-4",
_kargs_delete([... set((v or "").split(",")) & set(blocked)])) rebuilds set(blocked) for every initcall_blacklist= word.
usage: PYTHONPATH=<current tree>/src python3 -B k4_path.py"""
import time

from tgos.policy import checks, cmdline as kcmd


def timed(f) -> tuple[float, list]:
    t = time.process_time()
    out = f()
    return time.process_time() - t, out


for n in (5_000, 10_000, 20_000):
    cmd = kcmd.parse("/vmlinuz " + " ".join(f"initcall_blacklist=kexec_core_sysctl_init.{i}" for i in range(n)))
    blocked = checks._kexec_sysctl_blocked(cmd)
    as_is, a = timed(lambda: [f"{raw}={v}" for k, v, raw in cmd.spelled() if k == "initcall_blacklist" and set((v or "").split(",")) & set(blocked)])
    once = set(blocked)
    fixed, b = timed(lambda: [f"{raw}={v}" for k, v, raw in cmd.spelled() if k == "initcall_blacklist" and not once.isdisjoint((v or "").split(","))])
    assert a == b and len(blocked) == n
    print(f"{n:>7,} initcall_blacklist= words: K-4's expression as it is {as_is:6.2f} s, with the set built once {fixed:5.3f} s (same result)")
