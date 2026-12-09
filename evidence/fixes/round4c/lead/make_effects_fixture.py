#!/usr/bin/env python3
"""Turns the parameter sweeps into tests/fixtures/kernel/param-effects-<kernel>.tsv: every word that changed a visible protection state
on emulated VT-d or AMD-Vi, with 'rejected' (a gating check rejects the protected line with it, decided by the real evaluation) or
'accepted: <reason>'. A word that is neither stops the script: that is a finding.   usage (tgos-lab, repository root): python3 <this>"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]
import test_cmdline_semantics as cs  # noqa: E402

HERE = Path(__file__).resolve().parent
PROTECTED = cs.STOCK_ARGV + cs.PROTECTED
ACCEPTED = [
    (r"page_poison=", "ends init_on_alloc, but the page allocator then overwrites and checks every freed page itself (K6_REVIEWED)"),
    (r"(possible_cpus|maxcpus|nr_cpus|isolcpus)=", "fewer CPUs for the init; IOMMU, interrupt remapping and every other state stay as they were"),
    (r"debugfs=(off|no-mount)", "stricter than the default: debugfs is closed"),
    (r"lockdown=confidentiality", "stricter than integrity"),
    (r"(spec_store_bypass_disable|spectre_v2|spectre_v2_user)=on", "stricter than the default mitigation"),
    (r"selinux=0|lsm=lockdown,yama,bpf", "SELinux is missing, which K-6 or K-7 reports and D-009 does not count; lockdown and bpf (K-3, K-5) stay active"),
    (r"pci=(off|conf2)", "the kernel finds no PCI device at all: no disk, no graphics and no network, so TGOS does not start with it"),
    (r"(debug-alternative|early_ioremap_debug)(=|$)", "nothing is lost: the word fills the kernel log, and lines the sweep looks for fall out of "
     "its buffer; IOMMU groups and CPU flags, which are not read from the log, are unchanged (evidence/fixes/round4c/lead/log_overflow_check.txt)"),
    (r"(ignore_loglevel|debug)(=|$)", "nothing is lost: kernel messages appear between the state lines on the console"),
]


def main() -> int:
    eff: dict[str, dict] = {}
    for iommu in ("intel", "amd"):
        d = json.loads((HERE / f"param_sweep-{iommu}.json").read_text())
        for r in d["rows"]:
            if r["diff"]:
                eff.setdefault(r["word"], {})[iommu] = "does not start" if "BOOT" in r["diff"] else ", ".join(
                    f"{k}: {d['baseline'].get(k) or '-'} -> {v or '-'}" for k, v in sorted(r["diff"].items()))
    rows, findings, noboot = [], [], 0
    for w, e in eff.items():
        if all(v == "does not start" for v in e.values()):
            noboot += 1                              # no protection to judge
            continue
        text = re.sub(r"\s+", " ", " | ".join(f"{k}: {v}" for k, v in e.items()))[:400]
        if cs.appraise(PROTECTED + [w], "remote")[2]["failing"]:
            rows.append((w, text, "rejected"))
            continue
        why = next((t for rx, t in ACCEPTED if re.match(rx, w)), None)
        (rows if why else findings).append((w, text, f"accepted: {why}"))
    if findings:
        print("FINDINGS (a state changes, nothing rejects the word, no reason given):", *findings, sep="\n  ")
        return 1
    out = REPO / "tests/fixtures/kernel/param-effects-7.3.5-ogc3.1.fc45.x86_64.tsv"
    head = ["# Every kernel parameter that changed a protection of the booted TGOS kernel (7.3.5-ogc3.1.fc45, VIRTUAL hardware: emulated VT-d and AMD-Vi).",
            "# From evidence/fixes/round4c/lead/param_sweep.py: 4,471 words (every name in the kernel's parameter tables, several value forms), one boot",
            f"# each per IOMMU type; made by make_effects_fixture.py there. {noboot} more words keep the kernel from starting and are left out.",
            "# word<TAB>what changed<TAB>rejected (by a gating check, on the measured protected line) or accepted: reason"]
    out.write_text("\n".join(head + ["\t".join(r) for r in sorted(rows)]) + "\n", encoding="utf-8")
    print(f"{out.name}: {len(rows)} words, {sum(r[2] == 'rejected' for r in rows)} rejected, {noboot} that do not start left out")
    return 0


sys.exit(main())
