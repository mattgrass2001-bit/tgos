#!/usr/bin/env python3
"""Plants one fault at a time in a copy of lab/kernel-layer and says whether tests/test_kernel_layer.py notices it. From the repository's root: python3 evidence/kernel-layer/review/mutate.py"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FAULTS = [
    ("", "", "", None),
    # seal
    ("seal.c", "if (!(rc = mprotect((void *)at, length, PROT_READ))) { sealed", "if (!(rc = mprotect((void *)at, length, PROT_READ | PROT_WRITE))) { sealed", "seals nothing"),
    ("seal.c", "if (!(rc = mprotect((void *)at, length, PROT_READ))) { sealed", "if (!(rc = mprotect((void *)at, length, PROT_NONE))) { sealed", "takes the reading away too"),
    ("seal.c", "if (!(rc = mprotect((void *)at, length, PROT_READ))) { sealed", "if (!(rc = mprotect((void *)at, PAGE, PROT_READ))) { sealed", "seals the first page only"),
    ("seal.c", 'rc ? "failed: %s\\n"', 'rc == 7 ? "failed: %s\\n"', "says done after a refusal"),
    ("seal.c", '"seal %lx %lx", &at, &length) == 2 && !((at | length) % PAGE)', '"seal %lx %lx", &at, &length) == 2 && 1', "seal: no check for whole pages"),
    ("seal.c", '"audit %lx %lx", &at, &length) == 2 && !((at | length) % PAGE)', '"audit %lx %lx", &at, &length) == 2 && !(at = at / PAGE * PAGE, length = PAGE, 0)', "audit: takes parts of pages"),
    ("seal.c", "protect(page, PAGE, 1);", ";", "audit: does not close the page again"),
    ("seal.c", "\t\t\tnotes_used = 0;", "\t\t\t;", "tells the same writes twice"),
    ("seal.c", 'unsetenv("LD_PRELOAD");', ";", "goes on into the programs that QEMU starts"),
    # check
    ("seal.c", "if (r->kind == 'N') return", "if (0) return", "lets a switch turn that never turns"),
    ("seal.c", "if (n > r->length - in) return", "if (0) return", "lets a write go on behind its place"),
    ("seal.c", 'return whole(r, now) ? NULL : "a breakpoint', 'return 1 ? NULL : "a breakpoint', "a breakpoint on top of anything"),
    ("seal.c", "if (now[0] != 0xcc) return", "if (0) return", "the rest without a breakpoint before it"),
    ("seal.c", "return tail(r, new) ? NULL", "return tail(r, new) + 1 ? NULL", "any rest"),
    ("seal.c", 'return whole(r, now) ? NULL : "the finished', 'return 1 ? NULL : "the finished', "a finished instruction that is not looked at as a whole"),
    ("seal.c", "if (!low || at >= rules[low - 1].at + rules[low - 1].length) return", "if (!low) return", "a place reaches to the next one"),
    ("seal.c", "return is_function((int64_t)r->at + 5 + to);", "return is_function((int64_t)r->at + 5 + to) + 1;", "a changeable call may go anywhere"),
    ("seal.c", "return is_function((int64_t)r->at + 5 + to);", "return is_function((int64_t)r->at + to);", "a call's target without its own length"),
    ("seal.c", "b[0] == (r->kind == 'C' ? 0xe8 : 0xe9)", "(b[0] == 0xe8 || b[0] == 0xe9)", "a jump where only a call is right"),
    ("seal.c", "!memcmp(b, r->nothing, r->length) ||", "", "a switch cannot be turned off"),
    ("seal.c", "at <= functions[functions_n - 1]", "0", "takes functions in any order"),
    ("seal.c", "(rules_n && at < rules[rules_n - 1].at + rules[rules_n - 1].length)", "0", "takes places that overlap"),
    ("seal.c", "return text[2 * n] ? -1 : 0;", "return 0;", "takes bytes that are too long"),
    ("seal.c", "if (in == 1 && n == r->length - 1u)", "if (n == r->length - 1u)", "the rest at another byte"),
    ("seal.c", "!rules_n || checked.length || host_of(guest) != (uint8_t *)at", "checked.length", "checks without rules"),
    # guard
    ("seal.c", "a_program ? TO_PROGRAM : REFUSED", "a_program + 1 ? TO_PROGRAM : REFUSED", "the kernel may run any page"),
    ("seal.c", "if (runs) return is != DATA ? AGAIN", "if (runs) return is == KERNEL ? AGAIN", "two processors, one page: the second is refused"),
    ("seal.c", "is == DATA && !locked ? AGAIN", "is == DATA && !locked + 1 ? AGAIN", "a sealed constant: asks for ever"),
    ("seal.c", "return is == PROGRAM ? TO_DATA", "return is != DATA ? TO_DATA", "the kernel's code becomes data when it is written"),
    # the rules
    ("rules.py", "if key in once or NEVER.match(name):", "if key in once:", "the hooks' switches may turn"),
    ("rules.py", "if key in once or NEVER.match(name):", "if NEVER.match(name):", "switches that are read-only after the start may turn"),
    ("rules.py", "if NEVER.match(name) or at + 4", "if at + 4", "the hooks' calls may change"),
    ("rules.py", '"T" if tail else "C", name)))', '"C", name)))', "a call at a function's end is taken for one in the middle"),
    ("rules.py", '(("N", 5, name) if NEVER.match(name) else ("T", name))', '("T", name)', "the hooks' trampolines may change"),
    ("rules.py", "if there[:length] not in (jump, NOTHING[length]):", "if False:", "a list that does not fit the code"),
    ("rules.py", "key & ~3)\n        if not k.is_code(code):\n            continue", "key & ~3)", "takes places outside the code"),
    ("rules.py", "input=packed[:-4]", "input=packed", "zstd: the length behind the packed kernel is read as part of it"),
    ("rules.py", "if stop <= start or", "if", "takes an empty list"),
    # what a run is called
    ("run.py", '"error: kvm run failed Bad address" in qemu or', "True or", "every stop is the layer's"),
    ("run.py", 'mode in ("seal", "check") and', "True and", "a stop without a layer is the layer's"),
    ("run.py", 'mode == "guard" and bool(r.get("refused"))', 'mode == "guard"', "every stop with the guard is the layer's"),
    ("run.py", 'after == "getppid= version= kptr_restrict="', 'after != ""', "a hook that still works counts as switched off"),
    ("run.py", 'if "stopped" in r else "no end"', 'if "stopped" in r else "stopped by the layer"', "a run without an end is the layer's"),
    ("run.py", '+ guest[kind][0] - guest["code"][0]', "", "names constants without their distance from the code"),
    ("run.py", 'if set(found) != {"code", "rodata"} or not found["code"][0]:', "if False:", "goes on without knowing where the kernel lies"),
    ("run.py", 're.search(r"kprobe: [1-9]", guest)', 're.search(r"kprobe: ", guest)', "a kprobe that was not set counts"),
    ("whole.py", "(?:asks|stops): )", "asks: )", "who stopped asking is not told"),
    ("cost.py", 'zip(middle["none"], middle[layer])', 'zip(middle[layer], middle["none"])', "sides swapped"),
    ("cost.py", "drawn[250], drawn[9749]", "drawn[2500], drawn[7499]", "a range of 50 %"),
]
ROOT = Path.cwd()


def tried(fault) -> str:
    name, old, new, what = fault
    with tempfile.TemporaryDirectory() as d:
        for f in ("lab", "evidence/kernel-layer", "tests/test_kernel_layer.py"):
            to = Path(d) / f; to.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if (ROOT / f).is_dir() else shutil.copy)(ROOT / f, to)
        if what:
            p = Path(d) / "lab/kernel-layer" / name; s = p.read_text()
            assert s.count(old) == 1, (name, old, s.count(old))
            p.write_text(s.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_kernel_layer.py"], cwd=d, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
        if "'gcc'" in r.stdout and "CalledProcessError" in r.stdout:
            return f"DOES NOT COMPILE: {name}: {what}"
        return f"{'noticed' if r.returncode == 1 else 'NOT noticed' if not r.returncode else 'ERROR'}: {name}: {what}" if what else f"{'passes' if not r.returncode else 'FAILS'}: unchanged"


with ThreadPoolExecutor(4) as pool:
    for line in pool.map(tried, FAULTS):
        print(line)
