#!/usr/bin/env python3
"""Plants one fault at a time in a copy of lab/kernel-layer and says whether tests/test_kernel_layer.py notices it. From the repository's root: python3 evidence/kernel-layer/review/mutate.py"""
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FAULTS = [
    ("", "", "", None),
    ("seal.c", "at, length, PROT_READ)", "at, length, PROT_READ | PROT_WRITE)", "seals nothing"),
    ("seal.c", "at, length, PROT_READ)", "at, length, PROT_NONE)", "takes the reading away too"),
    ("seal.c", "at, length, PROT_READ)", "at, PAGE, PROT_READ)", "seals the first page only"),
    ("seal.c", 'rc ? "failed: %s\\n" : "done\\n"', '"done\\n"', "says done after a refusal"),
    ("seal.c", '"seal %lx %lx", &at, &length) == 2 && !((at | length) % PAGE)', '"seal %lx %lx", &at, &length) == 2 && 1', "seal: no check for whole pages"),
    ("seal.c", '"audit %lx %lx", &at, &length) == 2 && !((at | length) % PAGE)', '"audit %lx %lx", &at, &length) == 2 && !(at = at / PAGE * PAGE, length = PAGE, 0)', "audit: takes parts of pages"),
    ("seal.c", "protect(page, PAGE, 1);", ";", "audit: does not close the page again"),
    ("seal.c", "\t\t\tnotes_used = 0;", "\t\t\t;", "tells the same writes twice"),
    ("seal.c", 'unsetenv("LD_PRELOAD");', ";", "goes on into the programs that QEMU starts"),
    ("run.py", 'mode == "seal" and "error: kvm run failed Bad address" in qemu', "True", "every stop is the layer's"),
    ("run.py", 'and mode == "seal" and', "and", "a stop without a layer is the layer's"),
    ("run.py", 'if "stopped" in r else "no end"', 'if "stopped" in r else "stopped by the layer"', "a run without an end is the layer's"),
    ("run.py", '+ guest[kind][0] - guest["code"][0]', "", "names constants without their distance from the code"),
    ("run.py", 'if set(found) != {"code", "rodata"} or not found["code"][0]:', "if False:", "goes on without knowing where the kernel lies"),
    ("run.py", 're.search(r"kprobe: [1-9]", guest)', 're.search(r"kprobe: ", guest)', "a kprobe that was not set counts"),
    ("cost.py", 'zip(middle["none"], middle["seal"])', 'zip(middle["seal"], middle["none"])', "sides swapped"),
    ("cost.py", "drawn[250], drawn[9749]", "drawn[2500], drawn[7499]", "a range of 50 %"),
]
ROOT = Path.cwd()


def tried(fault) -> str:
    name, old, new, what = fault
    with tempfile.TemporaryDirectory() as d:
        for f in ("lab/kernel-layer", "evidence/kernel-layer", "tests/test_kernel_layer.py"):
            to = Path(d) / f; to.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if (ROOT / f).is_dir() else shutil.copy)(ROOT / f, to)
        if what:
            p = Path(d) / "lab/kernel-layer" / name; s = p.read_text()
            assert s.count(old) == 1, (name, old, s.count(old))
            p.write_text(s.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_kernel_layer.py"], cwd=d, capture_output=True, text=True)
        return f"{'noticed' if r.returncode == 1 else 'NOT noticed' if not r.returncode else 'ERROR'}: {name}: {what}" if what else f"{'passes' if not r.returncode else 'FAILS'}: unchanged"


with ThreadPoolExecutor(4) as pool:
    for line in pool.map(tried, FAULTS):
        print(line)
