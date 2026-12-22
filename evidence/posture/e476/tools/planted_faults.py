#!/usr/bin/env python3
"""Planted faults for E-476 (D-219): each one is put into the code, and the tests must fail on it.

    python3 evidence/posture/e476/tools/planted_faults.py CHECKOUT [words of a name...]

It changes files of CHECKOUT while it runs and puts them back: use a checkout of its own."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
C, P = "src/tgos/policy/checks.py", "src/tgos/policy/posture.py"


def one(rel, old, new):
    return [(rel, old, new)]


FAULTS = [
    ("the state is not counted", one(C, "    count_measured_state(checks, ctx)\n", "")),
    ("a version 1 word counts", one(C, "    if p.version >= 2:                                 # version 1", "    if True:                                 # version 1")),
    ("a contradicted check keeps its pass", one(C, "                c.status, c.basis = FAIL, \"measured\"\n", "                c.basis = \"measured\"\n")),
    ("a contradicted check keeps the reported basis", one(C, "                c.status, c.basis = FAIL, \"measured\"\n", "                c.status = FAIL\n")),
    ("a contradicted check does not say why", one(C, "            c.detail += f\" [measured by the initrd, K-13] {'; '.join(why)}.\"\n", "")),
    ("a check that fails already loses its remedy", one(C, "            if c.status != FAIL:\n                c.status, c.basis", "            if True:\n                c.status, c.basis")),
    ("the IOMMU's remedy is a restart", one(C, 'REMEDIATION["iommu_fw"] if name == "IO-1" else STATE_NOT_IN_EFFECT', "STATE_NOT_IN_EFFECT")),
    ("every remedy is the IOMMU's", one(C, 'REMEDIATION["iommu_fw"] if name == "IO-1" else STATE_NOT_IN_EFFECT', 'REMEDIATION["iommu_fw"]')),
    ("a failure becomes a pass", one(C, 'elif verdict == PASS and ctx.mode == "remote" and c.status == PASS:\n            c.basis = "measured"',
                                     'elif verdict == PASS and ctx.mode == "remote":\n            c.status, c.basis = PASS, "measured"')),
    ("a failure gets a pass's words", one(C, 'elif verdict == PASS and ctx.mode == "remote" and c.status == PASS:', 'elif verdict == PASS and ctx.mode == "remote":')),
    ("a local pass changes", one(C, 'elif verdict == PASS and ctx.mode == "remote" and c.status == PASS:', "elif verdict == PASS and c.status == PASS:")),
    ("an exempted handheld fails", one(C, "        if c is None or c.status == NA:  ", "        if c is None:  ")),
    ("an unread state fails", one(C, "        if verdict == FAIL:\n            c.detail +=", "        if verdict != PASS:\n            c.detail +=")),
    ("an unread state is taken as shown", one(C, 'elif verdict == PASS and ctx.mode == "remote" and c.status == PASS:', 'elif ctx.mode == "remote" and c.status == PASS:')),
    ("the text still says that the IOMMU cannot be proven", one(C, 'c.detail.replace(IO1_NOT_PROVABLE, "")', "c.detail")),
    ("the evidence still says that the hardware state is reported", one(C, '                c.evidence["hardware_state_basis"] = "measured"\n', "                pass\n")),
    ("a state is shown whatever is open", one(P, "not self.short.get(check) and not self.open.get(check)", "not self.short.get(check)")),
    ("no lockdown contradicts nothing", one(P, '(lockdown {p.lockdown})", "K-3")', '(lockdown {p.lockdown})")')),
    ("no BPF LSM contradicts nothing", one(P, 'was not among the running security modules", "K-5")', 'was not among the running security modules")')),
    ("unenforced signatures contradict nothing", one(P, '(sig_enforce N and no lockdown)", "K-2")', '(sig_enforce N and no lockdown)")')),
    ("kexec contradicts nothing", one(P, '(kernel.kexec_load_disabled 0)", "K-4")', '(kernel.kexec_load_disabled 0)")')),
    ("a missing IOMMU contradicts nothing", one(P, 'f.falls_short("no IOMMU was running", "IO-1")', 'f.falls_short("no IOMMU was running")')),
    ("IOMMUs without a group contradict nothing", one(P, 'f.falls_short("the IOMMUs had no group", "IO-1")', 'f.falls_short("the IOMMUs had no group")')),
    ("an identity group contradicts nothing", one(P, '{"check": "IO-1"}', '{"leaves_open": "IO-1"}')),
    ("an unknown kind of group contradicts IO-1", one(P, 'if k != "identity"}, {"leaves_open": "IO-1"})', 'if k != "identity"}, {"check": "IO-1"})')),
    ("lazy flushing contradicts IO-1", one(P, 'for k, n in lazy.items()))\n', 'for k, n in lazy.items()), "IO-1")\n')),
    ("a device without a group contradicts IO-1", one(P, 'for k, n in loose.items()), leaves_open="IO-1")\n    if not rawio', 'for k, n in loose.items()), "IO-1")\n    if not rawio')),
    ("a device without a group leaves IO-1 proven", one(P, 'for k, n in loose.items()), leaves_open="IO-1")\n    if not rawio', 'for k, n in loose.items()))\n    if not rawio')),
    ("group types that can change leave IO-1 proven", one(P, '"have changed an IOMMU group\'s type", leaves_open="IO-1")', '"have changed an IOMMU group\'s type")')),
    ("group types that can change fail IO-1", one(P, '"have changed an IOMMU group\'s type", leaves_open="IO-1")', '"have changed an IOMMU group\'s type", "IO-1")')),
    ("an unread field leaves its check proven", one(P, '        self.open.setdefault(check, []).append("the initrd could not read " + text)\n', "")),
    ("an unread lockdown level is K-4's", one(P, 'f.not_read("the lockdown level", "K-3")', 'f.not_read("the lockdown level", "K-4")')),
    ("an unread list of modules is K-3's", one(P, 'f.not_read("the security modules", "K-5")', 'f.not_read("the security modules", "K-3")')),
    ("K-2 is not decided by the state", one(P, 'STATE_CHECKS = ("K-2", "K-3",', 'STATE_CHECKS = ("K-3",')),
    ("IO-1 is not decided by the state", one(P, '"K-5", "IO-1")\nSAFE', '"K-5")\nSAFE')),
]
TESTS = ["tests/test_measured_state.py", "tests/test_posture.py"]
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(w in f[0] for w in ONLY)]
caught = 0
for name, edits in FAULTS:
    originals = {}
    try:
        for rel, old, new in edits:
            path = ROOT / rel
            text = path.read_text()
            originals.setdefault(path, text)
            assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
            path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": os.environ["PATH"]},
                           capture_output=True, text=True, timeout=900)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    ok = r.returncode == 1                              # 1: tests failed. Anything else is a fault of this tool.
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}", flush=True)
print(f"{caught}/{len(FAULTS)} planted faults caught")
sys.exit(caught != len(FAULTS))
