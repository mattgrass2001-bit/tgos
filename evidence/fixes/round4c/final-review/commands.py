#!/usr/bin/env python3
"""Final review: the removal commands a user sees, for hostile and odd words. Every 'sudo rpm-ostree kargs ...' text of every check is run
through a real bash with 'sudo' replaced by a function that prints its arguments; a canary shows whether anything else ran."""
import re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[4]; sys.path[:0] = [str(R / "src"), str(R / "tests")]
import test_cmdline_semantics as cs
P, G = cs.STOCK_ARGV + cs.PROTECTED, cs.STOCK_ARGV + cs.without("tgos.mode")
WORDS = ["init=/bin/sh", "init=a'b", 'init=a"b', "init=a`touch${IFS}CANARY`", "init=x;touch${IFS}CANARY", "initcall_blacklist=ima_init`touch${IFS}CANARY`",
         "initcall_blacklist=ima_init$(touch${IFS}CANARY)", "initcall_blacklist=a:_b,ima_init", "initcall_blacklist=ima_init;touch${IFS}CANARY:", "ima_hash=x;touch${IFS}CANARY", "ima_hash=x&touch${IFS}CANARY",
         "ima_template=x'`touch${IFS}CANARY`'", "init=/bin/sh -c x", 'init="/bin/sh -c x"', "-b", "--unit=a;touch${IFS}CANARY", "--crash-shell", "init=a\nb", "init=a\x1b[201~\ntouch CANARY\n", "init=a\x03touch CANARY\r",
         "initcall-blacklist=pci_iommu_init", "iommu=pt;touch${IFS}CANARY", "iommu=pt'", "memmap=64K$0x1000", "sysctl..kernel.x;touch${IFS}CANARY=1", "sysctl..kernel.x'=1", "bootconfig=x;touch", "init=é", "init=" + "'" * 900,
         "mem=4G mem=4G", "noxsave: x", "init=a: b", "init=\x85\x9b31m"]
def run(text):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        src = 'sudo(){ printf "ARG<%s>" "$@"; echo; }\n' + text + "\n"
        r = subprocess.run(["bash", "-c", src.replace("\0", "")], cwd=d, capture_output=True, timeout=10)
        return r, [p.name for p in Path(d).iterdir()]
for w in WORDS:
    for name, base in (("protected", P), ("general", G)):
        try: _, c, v = cs.appraise(base + [w.encode("utf-8", "surrogateescape").decode("latin-1")])
        except AssertionError as e: print(repr(w)[:60], name, "harness assertion", str(e)[:100]); continue
        print(f"\n{w[:70]!r} [{name}] {v['state']} {v['failing']}")
        for i, k in c.items():
            t = k.remediation or ""
            if "--delete=" not in t or "<parameter>" in t: 
                if "<parameter>" in t: print(f"   {i}: generic text")
                continue
            ticks = re.findall(r"`(sudo rpm-ostree.*?)`(?=; `sudo|\s\(spelled)", t, re.S)
            cmd = "\n".join(ticks) if ticks else re.sub(r", then reboot\.$", "", t.split("boot entry: ", 1)[-1], flags=re.S)
            r, files = run(cmd)
            got = re.findall(rb"ARG<(--delete=.*?)>(?=\n|ARG)", r.stdout, re.S)
            print(f"   {i}: {cmd[:150]!r}{'...' if len(cmd) > 150 else ''} len={len(t)}\n       -> {[g[:60] for g in got]} files={files} err={r.stderr[:80]}")
            if ticks:
                r, files = run("\n".join(f"`{x}`" for x in ticks))
                print(f"       pasted WITH the backticks: files={files} err={r.stderr[:100]}")
