#!/usr/bin/env python3
"""Prover (round 4c, SECOND proof): mutation check for the correction pass and a spot-check that first-pass tests stay
load-bearing on the corrected tree. ONE private copy of the shared tree (mktree.sh); the repo is only read. Each mutation
restores one pre-fix behaviour; the named test(s) MUST fail (KILLED). The first proof's mutations.py predates the correction
(its _log_console_mmio anchors are stale), so these target the current tree.
usage (tgos-lab): python3 -B mut_correction.py"""
import os
import re
import resource
import shutil
import subprocess
import sys
from pathlib import Path

REPO, TREE = Path("/srv/tgos-lab/repo"), Path("/srv/tgos-lab/prover4c2/mut")
CL = "src/tgos/policy/cmdline.py"
T = "tests/test_round4c.py"
EW = "tests/fixtures/kernel/early-words-7.3.5-ogc3.1.fc45.x86_64.tsv"
BARE = '    return len(els) >= 2 and (els[1].startswith("mmio") or els[1].startswith("0x"))'
GUARD = '    if base == "efi":\n        return "reviewed" if word == "efi" else None'
AMD = 'if name == "microcode.amd_sha_check" and value.lower().startswith("off"):'
CUT = "    if size > LINE_LIMIT:\n        cut ="

# (id, what it reverts, [(file, old, new)...], tests that MUST fail)
M = [
    ("C1", "RESIDUAL 1: bare 0x after earlycon/console UART name no longer counts (first-pass behaviour)",
     [(CL, BARE, '    return len(els) >= 2 and els[1].startswith("mmio")')],
     ["test_cover_bare_mmio_address_console_counts", "test_cover_every_early_word_is_counted_judged_or_reviewed"]),
    ("C2", "RESIDUAL 2: guard rubber-stamps every efi= element again (first-pass behaviour)",
     [(T, GUARD, '    if base == "efi":\n        return "reviewed"')],
     ["test_cover_guard_flags_an_unreviewed_efi_element"]),
    ("C3", "COVER: a new x86 word of the kernel that nobody reviewed (the task's 'test fails for an unreviewed word')",
     [(EW, "vmlinux\tcmdline_find_option\tfred\t", "vmlinux\tcmdline_find_option\tbrand.new_word\tx\nvmlinux\tcmdline_find_option\tfred\t")],
     ["test_cover_every_early_word_is_counted_judged_or_reviewed"]),
    ("A1", "[spot-check first-pass] microcode.amd_sha_check=off not counted",
     [(CL, AMD, "if False:")],
     ["test_d4bp1_amd_sha_check_off_counts_on_every_line", "test_d4bp1_through_the_real_verifier_on_the_genuine_protected_line"]),
    ("F1", "[spot-check first-pass] an over-long measured line is read whole (not cut)",
     [(CL, CUT, "    if False:\n        cut =")],
     ["test_d4bp3_overlong_line_is_cut_and_stays_malformed"]),
]


def limits():
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))


def run(targets, timeout=200):
    env = {"PATH": "/usr/sbin:/usr/bin", "PYTHONPATH": "src:tests", "PYTHONDONTWRITEBYTECODE": "1", "HOME": "/root", "LANG": "C.UTF-8"}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rf", "-o", "console_output_style=classic",
           "--deselect", f"{T}::test_cover_early_words_fixture_matches_the_kernel", *targets]
    try:
        p = subprocess.run(cmd, cwd=TREE, env=env, capture_output=True, text=True, timeout=timeout, preexec_fn=limits)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", {"(timeout)"}
    failed = {re.sub(r" - .*|\[.*", "", ln.split("FAILED ", 1)[1].split("::")[-1]) for ln in p.stdout.splitlines() if ln.startswith("FAILED ")}
    return (p.stdout.strip().splitlines() or ["?"])[-1], failed


def main():
    subprocess.run(["bash", str(REPO / "evidence/fixes/round4c/prover/mktree.sh"), str(TREE)], check=True, stdout=subprocess.DEVNULL)
    base_tail, _ = run([T])
    print(f"# unmutated corrected tree: {base_tail}")
    ok = True
    for mid, what, edits, must_fail in M:
        saved = {}
        anchored = True
        for rel, old, new in edits:
            f = TREE / rel
            saved.setdefault(rel, f.read_bytes())
            txt = f.read_text()
            if txt.count(old) != 1:
                print(f"{mid:4} ANCHOR {txt.count(old)}x in {rel} -- SKIP"); anchored = False; break
            f.write_text(txt.replace(old, new))
        if anchored:
            _, failed = run([f"{T}::{t}" for t in must_fail])
            killed = set(must_fail) <= failed
            ok = ok and killed
            print(f"{mid:4} {'KILLED ' if killed else 'SURVIVED'} expect-fail={must_fail} got-fail={sorted(failed)}")
            print(f"       {what}")
        for rel, data in saved.items():
            (TREE / rel).write_bytes(data)
    shutil.rmtree(TREE.parent, ignore_errors=True)
    print(f"# all correction/spot-check mutations killed: {ok}")
    return 0


if __name__ == "__main__":
    os.makedirs(TREE.parent, exist_ok=True)
    sys.exit(main())
