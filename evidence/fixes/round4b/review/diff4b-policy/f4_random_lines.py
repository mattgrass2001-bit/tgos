#!/usr/bin/env python3
"""Random byte lines through parse/k6_findings/ima_seal_params/iommu_*/K-4 helpers: no exception, and every finding names a word."""
import random, sys, traceback
from tgos.policy import checks, cmdline as kcmd, measured
r = random.Random(99)
FRAG = [b"mitigations=", b"off", b"auto,", b"no_user_kernel", b"sysctl.kernel.randomize_va_space=", b"sysctl//kernel/", b"norandmaps", b"initcall_blacklist=",
        b"kexec_core_sysctl_init", b",", b"=", b"-", b"--", b" ", b"\t", b"\xa0", b'"', b"\\", b"\x01", b"\xff", b"0x", b"0", b"2", b"-1", b"efi=", b"noefi", b"acpi=off",
        b"intremap=", b"nosid", b"container=", b"tgos.mode=protected", b"spectre_v2=off", b"kvm.nx_huge_pages=", b"retbleed=", b"\xc2\xb2", b"9" * 4400, b"LD_", b"."]
n = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
bad = 0
for i in range(n):
    data = b"(hd0)/k " + b"".join(r.choice(FRAG) if r.random() < .9 else bytes([r.randrange(1, 256)]) for _ in range(r.randint(1, 14)))
    try:
        c = kcmd.parse(data)
        k = kcmd.k6_findings(c)
        checks._k6_seal_findings(c), checks._kexec_sysctl_blocked(c), kcmd.iommu_prevented(c), kcmd.user_aslr_findings(c), kcmd.amd_force_isolation(c)
        [kcmd.as_written(c, checks._first_token(f)) for f in k.gating]
        assert all(isinstance(f, str) for f in k.all())
    except Exception:  # noqa: BLE001
        bad += 1
        if bad < 4:
            print(data[:200]); traceback.print_exc()
print(f"{n} lines, exceptions: {bad}")
