"""E-245: K-10 and the verdict for each spelling of KI-147, on the genuine 0.1.8 protected vector (local evaluate, as
`tgos status` runs it). Run from the repository's tests/ directory with PYTHONPATH=<src to judge>:. so that the same
test helpers judge the old and the new code."""
import test_k10_initrd_command as T
from test_boot_files import local

P = T.P018
CASES = [
    ("genuine 0.1.8 boot", T.LOG018),
    ("B-1 initrd newc:x:<published>", T.with_initrd(T.LOG018, f"newc:x:{P}")),
    ("B-2 initrd <published> -x", T.with_initrd(T.LOG018, f"{P} -x")),
    ("B-2 initrd <published> '' (empty word)", T.with_initrd(T.LOG018, f"{P} ")),
    ("B-3 initrd (hd0,gpt3)/missing.img; cat <published>", T.b3(False)),
    ("B-3 as above, PCR 9 label renamed", T.b3(True)),
]
for name, log in CASES:
    c, v = local(log, vec=T.V018)
    print(f"{name:52} K-10 {c['K-10'].status:5} verdict {v['state']:8} failing {v['failing']}")
