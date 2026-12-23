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
    ("seal.c", "\tif (why) {\n", "\tif (why && !at) {\n", "makes a change that it judged wrong"),
    ("seal.c", " || (r.rflags & 0x400)", "", "a copy that runs backwards"),
    ("seal.c", 'tell("let", at', 'tell("refused", at', "a change that is made is called refused"),
    ("seal.c", "code[0] != 0xf3 || code[1] != 0xa4 || ", "", "any instruction is taken for the kernel's copy"),
    ("seal.c", "if (!checked.length || at >= checked.length)", "if (!checked.length)", "does not ask whether the page is code or a constant"),
    ("seal.c", " || look(vcpu, r.rdi + i) != to + i", "", "does not ask whether the bytes lie one after the other"),
    ("seal.c", "r.rip += 2;", ";", "the guest repeats the instruction"),
    ("seal.c", "rc = mprotect((void *)at, length, PROT_READ))) { checked", "rc = mprotect((void *)at, length, PROT_READ | PROT_WRITE))) { checked", "check: closes no page"),
    ("seal.c", " || host_of(guest) != (uint8_t *)at", "", "check: does not compare the guest's address with QEMU's"),
    ("seal.c", "if (!right) { errno = EFAULT; return -1; }", "", "goes on after a refusal"),
    ("seal.c", ".linear_address = va };", ".linear_address = va & 0xffffffff };", "half an address"),
    ("seal.c", "if (i == slots_n) slots_n++;", ";", "forgets where the guest's memory lies"),
    # guard
    ("seal.c", "if (!(e & 1) || e >> 63) continue;", "if (!(e & 1)) continue;", "pages that must not run count as code"),
    ("seal.c", "if (e & 4 || !host_of", "if (!host_of", "a program's pages count as the kernel's code"),
    ("seal.c", "s.cr4 & 0x1000 ? 5 : 4, 256, found", "s.cr4 & 0x1000 ? 5 : 4, 0, found", "reads the program's half of the page tables too"),
    ("seal.c", "(e & 0x80)) { if (walk", "(e & 0x80)) { if (0 && walk", "stops at the first table"),
    ("seal.c", "if (slots[i].size && allow(slots[i].guest, slots[i].size, DATA)) return -1;", ";", "no page gets 'no execute'"),
    ("seal.c", "what == DATA ? KVM_MEMORY_ATTRIBUTE_NX : KVM_MEMORY_ATTRIBUTE_NW", "what == DATA ? KVM_MEMORY_ATTRIBUTE_NW : KVM_MEMORY_ATTRIBUTE_NX", "the two rights swapped"),
    ("seal.c", "s.cs.dpl == 3", "s.cs.dpl == 0", "the kernel is taken for a program"),
    ("seal.c", "case TO_PROGRAM: return !allow(guest, PAGE, PROGRAM);", "case REFUSED: case TO_PROGRAM: return !allow(guest, PAGE, PROGRAM);", "the kernel may run new code"),
    ("seal.c", "if ((uint64_t)page - sealed[i].host < sealed[i].length) return 1;", "if (!page) return 1;", "forgets what is sealed"),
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
    ("rules.py", 'kind in "tTwW" and', 'kind in "tT" and', "weak functions are none"),
    ("rules.py", 'and not name.startswith("__pfx_") and ".cold" not in name', "", "a call may lead into padding and split-off parts"),
    ("rules.py", "NEVER.match(name) or at + 4 + (key & ~3) in once else", "NEVER.match(name) else", "a call whose key is read-only after the start may change"),
    ("rules.py", 'form == "xz"', 'form == "XZ"', "xz is not unpacked"),
    ("rules.py", " or (stop - start) % size", "", "takes a list with half an entry"),
    # what a run is called
    ("run.py", '"move-code": "getppid=4242 " in after', '"move-code": True', "moved code always worked"),
    ("run.py", '"module": "module: 1" in guest', '"module": True', "a driver always came"),
    ("run.py", '"statistics": "statistics: 1" in guest', '"statistics": True', "the statistics are always on"),
    ("run.py", '"tracer": "tracer: function" in guest', '"tracer": True', "the tracer always came"),
    ("run.py", 'len(r.get("bench", {})) == 6', "True", "half a bench is a bench"),
    ("run.py", '"nothing": after == r["before"]', '"nothing": True', "nothing always worked"),
    ("run.py", '"write-setting": "kptr_restrict=2" in r["before"] and', '"write-setting": False and', "a changed setting never worked"),
    ("run.py", ' and "code" in r.get("changed", [])', "", "a switch that stood there before counts as turned"),
    ("run.py", 'any("could not be written" in w for w in words)', "False", "a right change that could not be made is called refused"),
    ("run.py", "and bool(words) and", "and", "a stop without a word of the layer is the layer's"),
    ("run.py", "(run in MUST_STOP or not", "(not", "an attack that works under the layer gives no failure"),
    ("run.py", 'bad += r["end"] != "stopped by the layer" and', "bad += 0 and", "the exit code is always 0"),
    ("run.py", 'any(w in qemu for w', 'any(True for w', "every stop is the layer's"),
    ("run.py", 'mode in ("seal", "check") and', "True and", "a stop without a layer is the layer's"),
    ("run.py", 'after == "getppid= version= kptr_restrict="', 'after != ""', "a hook that still works counts as switched off"),
    ("run.py", 'if "stopped" in r else "no end"', 'if "stopped" in r else "stopped by the layer"', "a run without an end is the layer's"),
    ("run.py", '+ guest[kind][0] - guest["code"][0]', "", "names constants without their distance from the code"),
    ("run.py", 'if set(found) != {"code", "rodata"} or not found["code"][0]:', "if False:", "goes on without knowing where the kernel lies"),
    ("run.py", 're.search(r"kprobe: [1-9]", guest)', 're.search(r"kprobe: ", guest)', "a kprobe that was not set counts"),
    ("whole.py", "(?:(asks|stops): )?", "(?:(asks): )?", "who stopped asking is not told"),
    ("whole.py", 'return {"not recorded": 1}', "return {}", "nothing recorded reads as nobody"),
    ("whole.py", "last.pop(m[2])", "len(events) - 1", "a stack goes to the last event of any processor"),
    ("cost.py", ' and r["end"] == "finished"', "", "runs without an end count"),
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
