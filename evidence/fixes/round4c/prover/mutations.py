#!/usr/bin/env python3
"""Prover (round 4c): mutation check of tests/test_round4c.py, written independently of the engineer's counterfactual.

Each mutation restores ONE pre-fix behaviour, or weakens ONE fix, in a PRIVATE COPY of the tree (mktree.sh; /srv/tgos-lab/prover4c/mut/<n>), runs
tests/test_round4c.py there and records every test that fails. [survival expected] marks mutations that a bound elsewhere makes harmless: they are
run to show exactly that. At the end: which test functions no mutation killed (controls and guards are expected there, regression tests not).
The shared repo is never edited. Every test process gets 2 GiB of address space and 240 s: some mutants ARE the freezes this round fixes.

usage (tgos-lab): python3 -B mutations.py [-j N] [--full] [ID ...]      --full: every surviving mutant is run against the WHOLE suite as well
"""
from __future__ import annotations

import concurrent.futures as cf
import os
import queue
import re
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO, WORK = Path("/srv/tgos-lab/repo"), Path("/srv/tgos-lab/prover4c/mut")
HERE = Path(__file__).resolve().parent
T = "tests/test_round4c.py"
CL, CK = "src/tgos/policy/cmdline.py", "src/tgos/policy/checks.py"
HS = "image/files/usr/libexec/tgos/tgos-protected-hardening"
EW = "tests/fixtures/kernel/early-words-7.3.5-ogc3.1.fc45.x86_64.tsv"
UK = "tests/fixtures/kernel/userspace-keys-tgos-0.1.1.tsv"

REGEN = "test_cover_early_words_fixture_matches_the_kernel"
AMD = 'if name == "microcode.amd_sha_check" and value.lower().startswith("off"):'
LDR = 'elif w == "dis_ucode_ldr" or (name == "microcode" and "dis_ucode_ldr" in value[:_MICROCODE_BUFFER - 1].split(",")):'
ADD = "    out.gating += microcode_findings(cmd) + log_address_findings(cmd)         # round 4c"
APIC = 'elif k in ("noapic", "nosmp") or (k == "maxcpus" and maxcpus_zero(v)):'
NXOFF = '    if v is None or v in ("force", "auto"):\n        return False\n    return v.lower() in ("off", "never") or kstrtobool(v) is False'
MMIO = 'if v and k in ("earlyprintk", "earlycon", "console") and any(e.startswith("mmio") for e in v.split(","))))'
CUT = "    if size > LINE_LIMIT:\n        cut ="
OLD_AS_WRITTEN = ("    return token if cmd is None else cmd.spelling.get(token, token)",
                  "    return next((_tok(r, v) for k, v, r in (cmd.spelled() if cmd is not None else []) if _tok(k, v) == token), token)")
OLD_INTEL = ("            out += [f\"{tok}: element '{el}' {effect}\" for effect, el in first.items()]",
             "            out += [f\"{tok}: element '{e}' disables Intel VT-d\" for e in v.split(\",\") if e.startswith(\"off\")]")
NOCUT = (CL, CUT, "    if False:\n        cut =")
IDENT = '(( ${#identity[@]} == 0 )) || log 5 "IOMMU groups in identity (passthrough) domains at boot: ${identity[*]} (recorded in $OUT; tgos status judges them in IO-1)"'


def drop(key: str) -> str:
    """The K6_REVIEWED entry `key` renamed, i.e. the review of that word is missing."""
    return f'    "{key}": "'


# (id, item, what the mutation does, [(file, old, new)...], survival expected)
M: list[tuple[str, str, str, list[tuple[str, str, str]], bool]] = [
    # --- D4BP-1 ---------------------------------------------------------------------------------------------------------------------
    ("A1", "D4BP-1", "microcode.amd_sha_check=off not counted (pre-r4c)", [(CL, AMD, "if False:")], False),
    ("A2", "D4BP-1", "exact value instead of the kernel's prefix", [(CL, AMD, 'if name == "microcode.amd_sha_check" and value.lower() == "off":')], False),
    ("A3", "D4BP-1", "read from the kernel's own tokens, so quotes and '--' hide it",
     [(CL, "    out = []\n    for w in cmd.x86_words():\n        name, _, value", "    out = []\n    for w in [t for _, _, t in cmd.tokens]:\n        name, _, value")], False),
    ("A4", "D4BP-1", "counted on protected lines only", [(CL, ADD, "    out.gating += (microcode_findings(cmd) if cmd.protected else []) + log_address_findings(cmd)")], False),
    ("A5", "D4BP-1", "only the LAST occurrence is judged",
     [(CL, AMD, 'if name == "microcode.amd_sha_check" and value.lower().startswith("off") and w == [x for x in cmd.x86_words() if x.startswith("microcode.amd_sha_check=")][-1]:')], False),
    ("A6", "D4BP-1", "every value counts (a false fail for =on)", [(CL, AMD, 'if name == "microcode.amd_sha_check":')], False),
    ("A7", "D4BP-1", "the name is matched as a prefix", [(CL, AMD, 'if name.startswith("microcode.amd_sha_check") and value.lower().startswith("off"):')], False),
    ("A8", "D4BP-1/5", "microcode findings advisory instead of gating", [(CL, ADD, "    out.advisory += microcode_findings(cmd)\n    out.gating += log_address_findings(cmd)")], False),
    # --- D4BP-5 ---------------------------------------------------------------------------------------------------------------------
    ("B1", "D4BP-5", "neither dis_ucode_ldr form counted (pre-r4c)", [(CL, LDR, "elif False:")], False),
    ("B2", "D4BP-5", "the old word dis_ucode_ldr not counted", [(CL, 'elif w == "dis_ucode_ldr" or (', "elif (")], False),
    ("B3", "D4BP-5", "microcode=...,dis_ucode_ldr not counted", [(CL, LDR, 'elif w == "dis_ucode_ldr":')], False),
    ("B4", "D4BP-5", "microcode= compared as one value", [(CL, '"dis_ucode_ldr" in value[:_MICROCODE_BUFFER - 1].split(",")', '"dis_ucode_ldr" == value')], False),
    ("B5", "D4BP-5", "microcode= searched as a substring", [(CL, '"dis_ucode_ldr" in value[:_MICROCODE_BUFFER - 1].split(",")', '"dis_ucode_ldr" in value')], False),
    ("B6", "D4BP-5", "microcode=force_minrev counts too (the brief forbids it)",
     [(CL, '"dis_ucode_ldr" in value[:_MICROCODE_BUFFER - 1].split(",")', 'set(value.split(",")) & {"dis_ucode_ldr", "force_minrev"}')], False),
    ("B7", "D4BP-5", "the kernel's 64-byte buffer not modelled", [(CL, "value[:_MICROCODE_BUFFER - 1].split", "value.split")], False),
    ("B8", "D4BP-5", "dis_ucode_ldr=1 counts (no bare flag)", [(CL, 'elif w == "dis_ucode_ldr" or (', 'elif name == "dis_ucode_ldr" or (')], False),
    # --- D4BP-6 ---------------------------------------------------------------------------------------------------------------------
    ("C1", "D4BP-6", "systemd.pull not counted", [(CL, '    "systemd.pull": "', '    "systemd.pull_x": "')], False),
    ("C2", "D4BP-6", "systemd.pull.success_action not counted", [(CL, '    "systemd.pull.success_action": "', '    "systemd.pull.success_action_x": "')], False),
    ("C3", "D4BP-6", "systemd.pull.failure_action not counted", [(CL, '    "systemd.pull.failure_action": "', '    "systemd.pull.failure_action_x": "')], False),
    ("C4", "D4BP-6", "composefs= not counted", [(CL, '    "composefs": "', '    "composefs_x": "')], False),
    ("C5", "D4BP-6", "composefs.digest= not counted", [(CL, '    "composefs.digest": "', '    "composefs.digest_x": "')], False),
    ("C6", "D4BP-6", "the rd. forms not counted", [(CL, '        base = k[3:] if k.startswith("rd.") else k', "        base = k")], False),
    ("C7", "D4BP-6", "counted on every line (a false fail off TGOS)", [(CL, "    if not cmd.protected:\n        return []\n    out: list[str] = []\n    options", "    out: list[str] = []\n    options")], False),
    # --- D4BP-7 ---------------------------------------------------------------------------------------------------------------------
    ("D1", "D4BP-7", "noapic, nosmp, maxcpus=0 not counted (pre-r4c)", [(CL, APIC, "elif False:")], False),
    ("D2", "D4BP-7", "noapic not counted", [(CL, '("noapic", "nosmp")', '("nosmp",)')], False),
    ("D3", "D4BP-7", "nosmp not counted", [(CL, '("noapic", "nosmp")', '("noapic",)')], False),
    ("D4", "D4BP-7", "maxcpus=0 not counted", [(CL, APIC, 'elif k in ("noapic", "nosmp"):')], False),
    ("D5", "D4BP-7", "maxcpus compared with the text '0'", [(CL, '(k == "maxcpus" and maxcpus_zero(v))', '(k == "maxcpus" and v == "0")')], False),
    ("D6", "D4BP-7", "every maxcpus= counts (false fail)", [(CL, '(k == "maxcpus" and maxcpus_zero(v))', 'k == "maxcpus"')], False),
    ("D7", "D4BP-7", "page_poison=1 counts (a false fail: it is a protection)",
     [(CL, '    "debugfs": (_is("on"), ', '    "page_poison": (lambda v: kstrtobool(v) is True, "x"),\n    "debugfs": (_is("on"), ')], False),
    ("D8", "D4BP-7", "the reason for page_poison is gone from the review", [(CL, drop("page_poison"), drop("page_poison_x"))], False),
    ("D9", "D4BP-7", "maxcpus=x (no digit: the kernel reads 0) not counted", [(CL, "    n = 0\n    for c in re.match(", "    if not t[:1].isdigit():\n        return False\n    n = 0\n    for c in re.match(")], False),
    # --- D4BP-4 ---------------------------------------------------------------------------------------------------------------------
    ("E1", "D4BP-4", "kstrtobool() before the kernel's keywords (round 4b)", [(CL, NXOFF, '    return v is not None and (v.lower() in ("off", "never") or kstrtobool(v) is False)')], False),
    ("E2", "D4BP-4", "'force' exempted in any case (FORCE is off for the kernel)", [(CL, 'v in ("force", "auto")', 'v.lower() in ("force", "auto")')], False),
    ("E3", "D4BP-4", "kstrtobool() values no longer counted", [(CL, '    return v.lower() in ("off", "never") or kstrtobool(v) is False\n\n\n# Other', '    return v.lower() in ("off", "never")\n\n\n# Other')], False),
    ("E4", "D4BP-4", "'never' no longer counted", [(CL, '    return v.lower() in ("off", "never") or kstrtobool(v) is False\n\n\n# Other', '    return v.lower() == "off" or kstrtobool(v) is False\n\n\n# Other')], False),
    # --- S4B-1 and D4BP-3 -----------------------------------------------------------------------------------------------------------
    ("F1", "D4BP-3", "an over-long line is read whole (pre-r4c)", [NOCUT], False),
    ("F2", "D4BP-3", "the marker is looked for in the cut line only", [(CL, 'malformed=malformed, marked=marked)', 'malformed=malformed)')], False),
    ("F3", "D4BP-3", "an over-long line is not malformed", [(CL, "    if size > X86_COMMAND_LINE_SIZE - 1:\n        malformed.append(", "    if size > X86_COMMAND_LINE_SIZE - 1:\n        (lambda x: None)(")], False),
    ("F4", "D4BP-3", "raw (in the signed result) is not cut", [(CL, 'raw=data.decode("utf-8", "replace") + cut', 'raw=whole.decode("utf-8", "replace")'), (CL, "    cut = \"\"\n", "    cut, whole = \"\", data\n")], False),
    ("F5", "S4B-1", "as_written() searches the line for every token AND the line is not cut", [(CL, *OLD_AS_WRITTEN), NOCUT], False),
    ("F6", "S4B-1", "one IOMMU finding per comma element (each quotes the whole parameter) AND the line is not cut", [(CL, *OLD_INTEL), NOCUT], False),
    ("F7", "S4B-1", "as_written() searches the line for every token; the line is cut", [(CL, *OLD_AS_WRITTEN)], True),
    ("F8", "S4B-1", "one IOMMU finding per comma element; the line is cut", [(CL, *OLD_INTEL)], False),
    ("F9", "S4B-1", "cmd.protected evaluated anew for every use; the line is cut", [(CL, "    @cached_property\n    def protected(self)", "    @property\n    def protected(self)")], True),
    ("F10", "S4B-1", "K-4 builds its set for every word; the line is cut", [(CK, "not blockers.isdisjoint((v or \"\").split(\",\"))", "set((v or \"\").split(\",\")) & set(blocked)")], True),
    ("F11", "S4B-1", "K-6 tests membership in a list; the line is cut", [(CK, "        known = set(k6.gating)\n", "        known = k6.gating[:]\n")], True),
    ("F12", "S4B-1", "the spelling map is rebuilt for every lookup", [(CL, "    @cached_property\n    def spelling(self)", "    @property\n    def spelling(self)")], False),
    ("F13", "D4BP-3", "LINE_LIMIT 100 times larger", [(CL, "LINE_LIMIT = 8 * X86_COMMAND_LINE_SIZE", "LINE_LIMIT = 800 * X86_COMMAND_LINE_SIZE")], False),
    # --- D4BP-2 ---------------------------------------------------------------------------------------------------------------------
    ("G1", "D4BP-2", "an identity group is a problem of the hardening unit again (pre-r4c)",
     [(HS, IDENT, '(( ${#identity[@]} == 0 )) || problems+=("IOMMU groups already in identity (passthrough) domains at boot: ${identity[*]}")')], False),
    ("G2", "D4BP-2", "the exemption for the iGPU on Linux >= 7.4 removed from IO-1", [(CK, "def igpu_exemption_applies(", "def igpu_exemption_applies(self, force_isolation):\n        return not force_isolation\n\n    def _unused_igpu(")], False),
    # --- COVER ----------------------------------------------------------------------------------------------------------------------
    ("H1", "COVER", "a new x86 word of the kernel that nobody reviewed (value form)", [(EW, "vmlinux\tcmdline_find_option\tfred\t", "vmlinux\tcmdline_find_option\tbrand.new_word\tx\nvmlinux\tcmdline_find_option\tfred\t")], False),
    ("H2", "COVER", "a new x86 flag of the kernel that nobody reviewed", [(EW, "vmlinux\tcmdline_find_option_bool\tnoxsave\t", "vmlinux\tcmdline_find_option_bool\tnobrandnew\tx\nvmlinux\tcmdline_find_option_bool\tnoxsave\t")], False),
    ("H3", "COVER", "a new decompressor word that nobody reviewed", [(EW, "decompressor\tcmdline_find_option\tacpi_rsdp", "decompressor\tcmdline_find_option\tbrandnew\ndecompressor\tcmdline_find_option\tacpi_rsdp")], False),
    ("H4", "COVER", "a new EFI stub word that nobody reviewed", [(EW, "EFI stub\tnext_arg\tnoinitrd\t", "EFI stub\tnext_arg\tbrandnew\tx\nEFI stub\tnext_arg\tnoinitrd\t")], False),
    ("H5", "COVER", "a new element of efi= that nobody reviewed", [(EW, "EFI stub\tparse_option_str\tefi=debug\t", "EFI stub\tparse_option_str\tefi=brandnew\tx\nEFI stub\tparse_option_str\tefi=debug\t")], False),
    ("H6", "COVER", "a row of the fixture deleted (microcode.amd_sha_check)", [(EW, "vmlinux\tcmdline_find_option\tmicrocode.amd_sha_check\tload_ucode_amd_bsp\n", "")], False),
    ("H7", "COVER", "a user-space key listed as counted that K-6 does not count", [(UK, "BOOTIF\t", "brandnew\tcounted\tx\nBOOTIF\t")], False),
    ("H8", "COVER", "a user-space key without a decision", [(UK, "BOOTIF\t", "brandnew\t \tx\nBOOTIF\t")], False),
    ("H9", "COVER", "MMIO log consoles not counted (pre-r4c)", [(CL, MMIO, "if False))")], False),
    ("H10", "COVER", "earlycon= not read as a log console", [(CL, '("earlyprintk", "earlycon", "console")', '("earlyprintk", "console")')], False),
    ("H11", "COVER", "console= not read as a log console", [(CL, '("earlyprintk", "earlycon", "console")', '("earlyprintk", "earlycon")')], False),
    ("H12", "COVER", "I/O-port consoles count too (false fail)", [(CL, 'any(e.startswith("mmio") for e in v.split(","))', 'any(e.startswith(("mmio", "io")) for e in v.split(","))')], False),
]
# the reasons of K6_REVIEWED, one by one: without its reason a reviewed word of the fixture must fail the COVER test
for _k in ("microcode", "fred", "noxsaveopt", "split_lock_detect", "no5lvl", "mem_encrypt", "acpi_rsdp", "hugepages", "hugepagesz", "nopentium", "quiet", "noinitrd", "video",
           "efi=disable_early_pci_dma", "efi=debug", "efi=nochunk", "efi=novamap", "efi=nosoftreserve"):
    M.append((f"R:{_k}", "COVER", f"K6_REVIEWED has no reason for '{_k}'", [(CL, drop(_k), drop(_k + "_x"))], False))


def limits() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))


def run_tests(tree: Path, targets: list[str], timeout: int = 240) -> tuple[str, list[str]]:
    env = {"PATH": "/usr/sbin:/usr/bin", "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "HOME": "/root", "LANG": "C.UTF-8"}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rf", "-o", "console_output_style=classic", *targets]
    try:
        p = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True, timeout=timeout, preexec_fn=limits)
    except subprocess.TimeoutExpired:
        return f"TIMEOUT after {timeout} s", ["(timeout: the tests did not end)"]
    failed = [re.sub(r" - .*", "", ln.split("FAILED ", 1)[1]) for ln in p.stdout.splitlines() if ln.startswith("FAILED ")]
    tail = (p.stdout.strip().splitlines() or ["?"])[-1]
    if p.returncode and not failed:
        failed = [f"(pytest exit {p.returncode}: {tail[:120]} {p.stderr.strip()[-120:]})"]
    return tail, failed


def one(trees: queue.Queue, mut, full: bool) -> dict:
    mid, item, what, edits, expected = mut
    tree = trees.get()
    saved: dict[str, bytes] = {}
    try:
        for rel, old, new in edits:
            f = tree / rel
            saved.setdefault(rel, f.read_bytes())
            text = f.read_text()
            if text.count(old) != 1:
                return {"id": mid, "item": item, "what": what, "state": f"ANCHOR {text.count(old)}x in {rel}", "failed": [], "summary": "", "expected": expected}
            f.write_text(text.replace(old, new))
        # a fixture mutation stands for "the next kernel has this word": its regenerated fixture has it too, so the test that compares the fixture with
        # the kernel would pass then, and the COVER test alone must notice (H6, a deleted row, is the case for the comparing test)
        alone = [f"--deselect={T}::{REGEN}"] if edits[0][0] == EW and mid != "H6" else []
        summary, failed = run_tests(tree, [T, *alone])
        state = "KILLED" if failed else "SURVIVED"
        if full and not failed:
            s2, f2 = run_tests(tree, ["tests/"], 600)
            summary += f" | whole suite: {s2}"
            if f2:
                state, failed = "KILLED by an older test", f2
        return {"id": mid, "item": item, "what": what, "state": state, "failed": failed, "summary": summary, "expected": expected}
    finally:
        for rel, data in saved.items():
            (tree / rel).write_bytes(data)
        trees.put(tree)


def main() -> int:
    args = sys.argv[1:]
    jobs = int(args[args.index("-j") + 1]) if "-j" in args else 3
    full = "--full" in args
    only = {a for i, a in enumerate(args) if not a.startswith("-") and (i == 0 or args[i - 1] != "-j")}
    muts = [m for m in M if not only or m[0] in only]
    trees: queue.Queue = queue.Queue()
    for n in range(jobs):
        subprocess.run(["bash", str(HERE / "mktree.sh"), str(WORK / str(n))], check=True, stdout=subprocess.DEVNULL)
        trees.put(WORK / str(n))
    print(f"# {time.strftime('%FT%TZ', time.gmtime())} {len(muts)} mutations of private copies, {jobs} at a time; unmutated: {run_tests(WORK / '0', [T])[0]}", flush=True)
    survived, killed_by = [], {}
    with cf.ThreadPoolExecutor(jobs) as pool:
        for r in pool.map(lambda m: one(trees, m, full), muts):
            if not r["state"].startswith("KILLED"):
                survived.append(r)
            print(f"{r['id']:8} {r['item']:9} {r['state']:9}{' [survival expected]' if r['expected'] and r['state'] == 'SURVIVED' else ''} {r['what']} :: {r['summary']}", flush=True)
            for t in r["failed"][:3]:
                print(f"            {t[:190]}")
            if len(r["failed"]) > 3:
                print(f"            ... {len(r['failed']) - 3} more")
            for t in r["failed"]:
                killed_by.setdefault(t.split("::")[-1].split("[")[0], []).append(r["id"])
    print(f"\n# survivors: {[(r['id'], 'expected' if r['expected'] else 'NOT EXPECTED', r['state']) for r in survived]}")
    if not only:
        print("\n# every test function of tests/test_round4c.py and the mutations that make it fail")
        for fn in re.findall(r"^def (test_\w+)", (REPO / T).read_text(), re.M):
            ids = list(dict.fromkeys(killed_by.get(fn, [])))
            print(f"  {fn:88} {', '.join(ids) or '-- none (control/guard?)'}")
    for n in range(jobs):
        shutil.rmtree(WORK / str(n), ignore_errors=True)
    return 0


if __name__ == "__main__":
    os.makedirs(WORK, exist_ok=True)
    sys.exit(main())
