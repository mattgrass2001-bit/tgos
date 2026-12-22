#!/usr/bin/env python3
"""Planted faults for E-476 (D-219): each one is put into the code, and the tests must fail on it.

    python3 evidence/posture/e476/tools/planted_faults.py CHECKOUT [words of a name...]

CHECKOUT stays as it is: four copies of it are changed in turn."""
import os
import queue
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORKERS = 4

ROOT = Path(sys.argv[1]).resolve()
C, P = "src/tgos/policy/checks.py", "src/tgos/policy/posture.py"


def one(rel, old, new):
    return [(rel, old, new)]


CALL = "    count_measured_state(checks, ctx)              # after the rules above: it rests on K-10, which they may take back\n"
FAULTS = [
    ("the state is not counted", one(C, CALL, "")),
    ("the state is counted before K-10 may be taken back (RS476-1)", [(C, CALL, ""), (C, "    add(posture_check(mb, cmd, wk, ctx, checks))\n", "    add(posture_check(mb, cmd, wk, ctx, checks))\n    count_measured_state(checks, ctx)\n")]),
    ("K-10 is not looked at", one(C, "k10 is None or k10.status != PASS or k6", "k10 is None or k6")),
    ("a version 1 word counts", one(C, "    if p.version >= 2:                                 # version 1", "    if True:                                 # version 1")),
    ("a contradicted check keeps its pass", one(C, "                c.status = WARN if name == \"IO-2\" else FAIL\n", "                pass\n")),
    ("an unknown that is contradicted stays unknown (RS476-6)", one(C, "            if c.status in (PASS, UNKNOWN):\n", "            if c.status == PASS:\n")),
    ("IO-2 fails instead of warning", one(C, 'c.status = WARN if name == "IO-2" else FAIL', "c.status = FAIL")),
    ("a contradicted check keeps the reported basis", one(C, "NO_IOMMU in why else STATE_NOT_IN_EFFECT)\n            c.basis = \"measured\"\n", "NO_IOMMU in why else STATE_NOT_IN_EFFECT)\n")),
    ("a contradicted check does not say why", one(C, "            c.detail += f\" [measured by the initrd, K-13] {'; '.join(why)}.\"\n", "")),
    ("a check that fails already loses its remedy", one(C, "            if c.status in (PASS, UNKNOWN):\n", "            if True:\n")),
    ("the IOMMU's remedy is a restart", one(C, 'REMEDIATION["iommu_fw"] if NO_IOMMU in why else STATE_NOT_IN_EFFECT', "STATE_NOT_IN_EFFECT")),
    ("every remedy is the IOMMU's", one(C, 'REMEDIATION["iommu_fw"] if NO_IOMMU in why else STATE_NOT_IN_EFFECT', 'REMEDIATION["iommu_fw"]')),
    ("K-5's remedy is a restart (RS476-4)", one(C, 'REMEDIATION["bpf"] if name == "K-5" else\n', 'STATE_NOT_IN_EFFECT if name == "K-5" else\n')),
    ("a failure becomes a pass", [(C, 'met = verdict == PASS and ctx.mode == "remote" and c.status == PASS', 'met = verdict == PASS and ctx.mode == "remote"'),
                                  (C, '        if met:\n            c.basis = "measured"', '        if met:\n            c.status, c.basis = PASS, "measured"')]),
    ("a failure gets a pass's words", one(C, 'met = verdict == PASS and ctx.mode == "remote" and c.status == PASS', 'met = verdict == PASS and ctx.mode == "remote"')),
    ("a local pass changes", one(C, 'met = verdict == PASS and ctx.mode == "remote" and c.status == PASS', "met = verdict == PASS and c.status == PASS")),
    ("the contradiction counts only remotely", one(C, "        elif verdict == FAIL:\n            c.detail +=", '        elif verdict == FAIL and ctx.mode == "remote":\n            c.detail +=')),
    ("an exempted handheld fails (RS476-2)", one(C, 'if name == "IO-1" and c.evidence.get("handheld"):', "if False:")),
    ("an exempted handheld passes", one(C, "                    c.status, c.detail = NA, ", "                    c.detail = ")),
    ("an unread state fails", one(C, "        elif verdict == FAIL:\n            c.detail +=", "        elif verdict != PASS:\n            c.detail +=")),
    ("an unread state is taken as shown", one(C, 'met = verdict == PASS and ctx.mode == "remote" and c.status == PASS', 'met = verdict != FAIL and ctx.mode == "remote" and c.status == PASS')),
    ("an unread state is recorded as shown", one(C, '.get(verdict, "not shown")', '.get(verdict, "shown")')),
    ("the text still says what cannot be proven", one(C, 'c.detail.replace(NOT_PROVEN.get(name, "\\0"), "." if name == "K-5" else "")', "c.detail")),
    ("a failure still says that nothing records the state (RS476-4)", one(C, "        if verdict == FAIL or met:\n", "        if met:\n")),
    ("the evidence still says that the hardware state is reported", one(C, '                c.evidence["hardware_state_basis"] = "measured"\n', "                pass\n")),
    ("IO-1 does not say what the word leaves out (RS476-5)", one(C, '            if name == "IO-1":\n                c.detail += (" It holds', '            if False:\n                c.detail += (" It holds')),
    ("the evidence holds tuples (RS476-7)", one(C, "[PASS, []] if f.shows(c)", "(PASS, []) if f.shows(c)")),
    ("a state is shown whatever is open", one(P, "not self.short.get(check) and not self.open.get(check)", "not self.short.get(check)")),
    ("no lockdown contradicts nothing", one(P, '(lockdown {p.lockdown})", "K-3")', '(lockdown {p.lockdown})")')),
    ("confidentiality shows K-3 (RS476-3)", one(P, 'which K-3 cannot confirm", "K-3")', 'which K-3 cannot confirm")')),
    ("no BPF LSM contradicts nothing", one(P, 'was not among the running security modules", "K-5")', 'was not among the running security modules")')),
    ("unenforced signatures contradict nothing", one(P, '(sig_enforce N and no lockdown)", "K-2")', '(sig_enforce N and no lockdown)")')),
    ("unread signatures are K-3's (RS476-6)", one(P, 'f.not_read("whether module signatures are enforced", "K-2")', 'f.not_read("whether module signatures are enforced", "K-3")')),
    ("kexec contradicts nothing", one(P, '(kernel.kexec_load_disabled 0)", "K-4")', '(kernel.kexec_load_disabled 0)")')),
    ("a missing IOMMU contradicts nothing", one(P, 'f.falls_short(NO_IOMMU, "IO-1")', "f.falls_short(NO_IOMMU)")),
    ("IOMMUs without a group contradict nothing", one(P, 'f.falls_short("the IOMMUs had no group", "IO-1")', 'f.falls_short("the IOMMUs had no group")')),
    ("an identity group contradicts nothing", one(P, '{"check": "IO-1"}', '{"leaves_open": ("IO-1",)}')),
    ("an unknown kind of group contradicts IO-1", one(P, 'if k != "identity"}, {"leaves_open": ("IO-1",)})', 'if k != "identity"}, {"check": "IO-1"})')),
    ("lazy flushing contradicts IO-1", one(P, 'for k, n in lazy.items()), "IO-2")\n', 'for k, n in lazy.items()), "IO-1")\n')),
    ("lazy flushing contradicts nothing (RS476-8)", one(P, 'for k, n in lazy.items()), "IO-2")\n', 'for k, n in lazy.items()))\n')),
    ("no group at all shows strict flushing", one(P, '            f.does_not_show("no device was in an IOMMU group", "IO-2")\n', "            pass\n")),
    ("a device without a group contradicts IO-1", one(P, 'for k, n in loose.items()), leaves_open=("IO-1",))\n    if not rawio', 'for k, n in loose.items()), "IO-1")\n    if not rawio')),
    ("a device without a group leaves IO-1 proven", one(P, 'for k, n in loose.items()), leaves_open=("IO-1",))\n    if not rawio', 'for k, n in loose.items()))\n    if not rawio')),
    ("group types that can change leave IO-1 proven", one(P, '"have changed an IOMMU group\'s type", leaves_open=("IO-1", "IO-2"))', '"have changed an IOMMU group\'s type", leaves_open=("IO-2",))')),
    ("group types that can change leave IO-2 proven", one(P, '"have changed an IOMMU group\'s type", leaves_open=("IO-1", "IO-2"))', '"have changed an IOMMU group\'s type", leaves_open=("IO-1",))')),
    ("group types that can change fail IO-1", one(P, '"have changed an IOMMU group\'s type", leaves_open=("IO-1", "IO-2"))', '"have changed an IOMMU group\'s type", "IO-1")')),
    ("an unread field leaves its check proven", one(P, '        self.does_not_show("the initrd could not read " + text, *checks)\n', "")),
    ("an unread lockdown level is K-4's", one(P, 'f.not_read("the lockdown level", "K-3")', 'f.not_read("the lockdown level", "K-4")')),
    ("an unread list of modules is K-3's", one(P, 'f.not_read("the security modules", "K-5")', 'f.not_read("the security modules", "K-3")')),
    ("unread groups leave IO-2 proven", one(P, 'f.not_read("the IOMMU groups", "IO-1", "IO-2")', 'f.not_read("the IOMMU groups", "IO-1")')),
    ("too many identity devices are not IO-1's (RS476-6)", one(P, '(the word names at most two devices)", "IO-1")', '(the word names at most two devices)", "K-5")')),
    ("an unread kernel is not IO-1's (RS476-6)", one(P, '"GPU was the IOMMU driver\'s choice", "IO-1")\n        return len(shaped)', '"GPU was the IOMMU driver\'s choice", "K-5")\n        return len(shaped)')),
    ("unread memory encryption is not IO-1's (RS476-6)", one(P, '"AMD APU\'s GPU", "IO-1")', '"AMD APU\'s GPU", "K-5")')),
    ("a GPU without a card is not IO-1's (RS476-6)", one(P, '"had not registered a card when the initrd read the state", "IO-1")', '"had not registered a card when the initrd read the state", "K-5")')),
    ("K-2 is not decided by the state", one(P, 'STATE_CHECKS = ("K-2", "K-3",', 'STATE_CHECKS = ("K-3",')),
    ("IO-1 is not decided by the state", one(P, '"K-5", "IO-1", "IO-2")\n', '"K-5", "IO-2")\n')),
    ("IO-2 is not decided by the state", one(P, '"K-5", "IO-1", "IO-2")\n', '"K-5", "IO-1")\n')),
]
TESTS = ["tests/test_measured_state.py", "tests/test_posture.py"]
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(w in f[0] for w in ONLY)]


def run(fault, root: Path) -> tuple[bool, str]:
    name, edits = fault
    originals = {}
    try:
        for rel, old, new in edits:
            path = root / rel
            text = path.read_text()
            originals.setdefault(path, text)
            assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
            path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=root, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": os.environ["PATH"]},
                           capture_output=True, text=True, timeout=900)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    ok = r.returncode == 1                              # 1: tests failed. Anything else is a fault of this tool.
    return ok, f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}"


with tempfile.TemporaryDirectory() as tmp:
    free = queue.Queue()
    for n in range(WORKERS):
        copy = Path(tmp) / str(n)
        for part in ("src", "tests", "image", "data", "lab", "tools", "bench"):
            shutil.copytree(ROOT / part, copy / part, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        free.put(copy)

    def one_fault(fault):
        root = free.get()
        try:
            return run(fault, root)
        finally:
            free.put(root)

    with ThreadPoolExecutor(WORKERS) as pool:
        results = []
        for ok, line in pool.map(one_fault, FAULTS):
            results.append(ok)
            print(line, flush=True)
print(f"{sum(results)}/{len(FAULTS)} planted faults caught")
sys.exit(not all(results))
