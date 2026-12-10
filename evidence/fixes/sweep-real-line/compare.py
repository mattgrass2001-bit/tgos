#!/usr/bin/env python3
"""Compares the real-line sweep (param_sweep.py next to this file) with E-044's sweep on its hand-typed line.

For every word booted in both sweeps (same IOMMU type) it lists
  (a)  words that lose a protection on the real line and did not on E-044's line,
  (b)  the reverse,
  (a2) words that lose a protection on both lines, but not the same one(s),
  (c)  THE FINDINGS: words that lose a protection on the real line and that neither K-6 nor IO-1 rejects there (every word of
       the real-line run, extra words included),
and also words that start on one line and not on the other, and words whose K-6/IO-1 decision differs between the two lines.

'Loses a protection': a state of the probe differs from the baseline and judge() ranks the change as a loss: a state that could be
read and is gone, a lower lockdown level, sysctl, ASLR or IPE enforce value (unprivileged_bpf_disabled: 1 is locked, 2 can be
undone by root, 0 is open), an LSM gone from the list, fewer IOMMU groups or another domain type than DMA, a 'yes' that became
'no', heap init off, debugfs mounting or /dev/mem opening where they did not, a mitigation that says 'Vulnerable' or
'IBPB/STIBP: disabled', module signatures or KASLR off. A change it cannot rank (fewer CPUs, another mitigation text, more IMA
measurements, kernel messages between the state lines) is shown as 'unranked': E-044 asked for a decision on every changed
state, so (c) lists those words too, after the losses. A stricter change (a higher lockdown level, debugfs closed) is no loss.
A word that does not start has no state to judge, as in E-044. Each word in (c) carries what is known about it already: E-044's
decision from tests/fixtures/kernel/param-effects-*.tsv, a decision on record (KNOWN), and the full evaluation the sweep recorded.

usage: python3 -B compare.py [NEW.json ...] [--old-dir DIR] [--fixture TSV] [--out FILE]
       NEW: results of param_sweep.py (default: real-line-*.json next to this file); OLD: <old-dir>/param_sweep-<iommu>.json
       (default evidence/fixes/round4c/lead, E-044's results)
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OLD_DIR = REPO / "evidence/fixes/round4c/lead"
FIXTURE = next(iter(sorted((REPO / "tests/fixtures/kernel").glob("param-effects-*.tsv"))), None)

LEVEL = {"none": 0, "integrity": 1, "confidentiality": 2}
RANK = {     # a higher rank is stricter
    "kexec_load_disabled": int, "user_aslr": int, "ptrace_scope": int, "kptr_restrict": int, "dmesg_restrict": int,
    "perf_event_paranoid": int, "unprivileged_bpf_disabled": lambda v: {"0": 0, "2": 1, "1": 2}[v], "iommu_groups": int,
    "ipe_enforce": int, "lockdown": lambda v: LEVEL[re.search(r"\[(\w+)\]", v).group(1)],
}
GONE = ("-", "", "(absent)", "absent")
KNOWN = [    # decisions on record that a word of (c) falls under (the lead decides whether they still hold on the real line)
    (r"sysctl[./]kernel[./](yama[./]ptrace_scope|kptr_restrict|dmesg_restrict|perf_event_paranoid|unprivileged_bpf_disabled)=",
     "round 4 DV-R01 (evidence/fixes/round4/review-summary.md): a lowered K-9 sysctl on the measured protected line stays met; the "
     "skeptic refuted it as specified behaviour (K-9 informational, D-008 item 4 and D-006; PM-2 compares running with measured)"),
]


def judge(key: str, base: str, new: str) -> str:
    """'loss', 'gain' or 'unranked' for a probe state that changed from `base` to `new`."""
    if new in GONE and base not in GONE:
        return "loss"                                   # a state that could be read is gone
    if key in RANK:
        try:
            a, b = RANK[key](base), RANK[key](new)
        except (ValueError, KeyError, AttributeError, TypeError):
            return "loss"                               # not a value the kernel writes there (or text mixed in): fail closed
        return "loss" if b < a else "gain" if b > a else "unranked"
    if key == "sig_enforce":
        return "loss" if new != "Y" else "gain"
    if key == "lsm":
        return "loss" if set(base.split(",")) - set(new.split(",")) else "unranked"
    if key == "iommu_types":
        return "loss"                                   # the baseline is DMA (translated, strict invalidation); anything else is not
    if key == "kaslr":
        return "loss" if new != "on" else "gain"
    if key in ("irq_remapping", "dma_remapping", "rodata", "nx") or key.startswith("cpu_"):
        return "loss" if base == "yes" else "gain" if new == "yes" else "unranked"
    if key == "autoinit":
        return "loss" if base.endswith(":on") else "unranked"
    if key == "debugfs":
        return "gain" if new == "refused" else "loss"
    if key == "devmem":
        return "loss" if new == "OPEN" else "gain"
    if key == "ipe_fs":
        return "loss" if new == "absent" else "unranked"
    if key.startswith("vuln_"):
        return "loss" if "Vulnerable" in new or re.search(r"\b(IBPB|STIBP): disabled", new) else "unranked"
    return "unranked"                                   # cpus, ima, ima_count, evm, ipe_policies, ipe_success_audit, ...


def effects(d: dict) -> dict[str, dict]:
    base, out = d["baseline"], {}
    for r in d["rows"]:
        e = {"rejected_by": r.get("rejected_by", []), "verdict": r.get("verdict"), "extra": r.get("extra", False),
             "noboot": r["diff"].get("BOOT"), "loss": {}, "unranked": {}, "gain": {}}
        if not e["noboot"]:
            for k, v in r["diff"].items():
                b = base.get(k, "(absent)")
                e[judge(k, b, v)][k] = (b, v)
        out[r["word"]] = e
    return out


def state(k: str, b: str, n: str) -> str:
    if k == "lsm":
        gone, new = [x for x in b.split(",") if x not in n.split(",")], [x for x in n.split(",") if x not in b.split(",")]
        return "lsm: " + ",".join([f"-{x}" for x in gone] + [f"+{x}" for x in new])
    return f"{k}: {b or '-'} -> {n or '-'}"


def states(s: dict) -> str:
    return "; ".join(state(k, b, n) for k, (b, n) in s.items())


def verdict_text(v) -> str:
    if isinstance(v, dict):
        return "full evaluation: " + v["state"] + (" (" + ", ".join(v["failing"]) + ")" if v["failing"] else "")
    return f"full evaluation: {v}" if v else ""


def fixture() -> dict[str, str]:
    if not FIXTURE:
        return {}
    return {f[0]: f[2] for f in (ln.split("\t") for ln in FIXTURE.read_text(encoding="utf-8").splitlines()
                                 if ln and not ln.startswith("#")) if len(f) >= 3}


def known(word: str) -> str:
    return next((t for rx, t in KNOWN if re.match(rx, word)), "")


def compare(new_path: Path, old_dir: Path, fix: dict[str, str]) -> list[str]:
    nd = json.loads(new_path.read_text())
    io = nd.get("iommu") or ("amd" if "amd" in new_path.name else "intel")
    old_path = old_dir / f"param_sweep-{io}.json"
    od = json.loads(old_path.read_text())
    ne, oe = effects(nd), effects(od)
    both = [w for w in ne if w in oe]
    nb, ob = nd["baseline"], od["baseline"]
    lines = [f"######## {new_path.name} (real line) against {old_path.relative_to(REPO) if old_path.is_relative_to(REPO) else old_path} "
             f"(E-044), --iommu {io}",
             f"real line:   {nd.get('protected')}", f"E-044 line:  {od.get('protected')}",
             f"words: {len(ne)} in the real-line run ({sum(e['extra'] for e in ne.values())} extra), {len(oe)} in E-044's, {len(both)} in both",
             "baseline states that differ: " + ("; ".join(state(k, ob[k], nb[k]) for k in nb if k in ob and nb[k] != ob[k]) or "none"),
             "states only the real-line probe reads: " + (", ".join(f"{k}={nb[k]}" for k in nb if k not in ob) or "none"),
             "states only E-044's probe reads: " + (", ".join(k for k in ob if k not in nb) or "none"), ""]

    def weak(e):
        return bool(e["loss"])

    def row(w, e, old=None, notes=True):
        text = f"  {w}{' [+]' if e['extra'] else ''}   K-6/IO-1 here: {','.join(e['rejected_by']) or '-'}"
        if e["noboot"]:
            text += f"; does not start: {e['noboot']}"
        if e["loss"]:
            text += f"\n      LOSES: {states(e['loss'])}"
        if e["unranked"]:
            text += f"\n      unranked: {states(e['unranked'])}"
        if e["gain"]:
            text += f"\n      stricter: {states(e['gain'])}"
        if old is not None:
            text += ("\n      E-044: " + (f"does not start: {old['noboot']}" if old["noboot"] else
                                         "; ".join(x for x in (f"loses {states(old['loss'])}" if old["loss"] else "",
                                                               f"unranked {states(old['unranked'])}" if old["unranked"] else "",
                                                               f"stricter {states(old['gain'])}" if old["gain"] else "") if x)
                                         or "no visible effect")
                     + f"; K-6/IO-1 there: {','.join(old['rejected_by']) or '-'}")
        if notes:
            for t in (verdict_text(e["verdict"]), f"E-044 fixture: {fix[w]}" if w in fix else "", f"on record: {known(w)}" if known(w) else ""):
                if t:
                    text += f"\n      {t}"
        return text

    a = [w for w in both if weak(ne[w]) and not weak(oe[w]) and not oe[w]["noboot"]]
    a_new_states = [w for w in a if all(k not in ob for k in ne[w]["loss"])]
    b = [w for w in both if weak(oe[w]) and not weak(ne[w]) and not ne[w]["noboot"]]
    a2 = [w for w in both if weak(ne[w]) and weak(oe[w]) and ne[w]["loss"] != oe[w]["loss"]]
    c = [w for w in ne if weak(ne[w]) and not ne[w]["rejected_by"]]
    c2 = [w for w in ne if not weak(ne[w]) and ne[w]["unranked"] and not ne[w]["rejected_by"]]
    noboot = [w for w in both if bool(ne[w]["noboot"]) != bool(oe[w]["noboot"])]
    decided = [w for w in both if sorted(ne[w]["rejected_by"]) != sorted(oe[w]["rejected_by"])]
    new_only = [w for w in ne if w not in oe]
    lines += [f"== (a) loses a protection on the real line, not on E-044's line: {len(a)} ({len(a_new_states)} of them only in states "
              "E-044's probe did not read)"] + [row(w, ne[w], oe[w]) for w in a] + [""]
    lines += [f"== (b) loses a protection on E-044's line, not on the real line: {len(b)}"] + [row(w, ne[w], oe[w]) for w in b] + [""]
    lines += [f"== (a2) loses a protection on both lines, but not the same: {len(a2)}"] + [row(w, ne[w], oe[w]) for w in a2] + [""]
    fresh = [w for w in c if w not in fix and not known(w)]
    lines += [f"== (c) FINDINGS: loses a protection on the real line, and neither K-6 nor IO-1 rejects it there: {len(c)} "
              f"({len(fresh)} with no decision on record: {', '.join(fresh) or 'none'})"]
    lines += [row(w, ne[w], oe.get(w)) for w in c] + [""]
    lines += [f"== (c2) changes a state judge() cannot rank, and neither K-6 nor IO-1 rejects it: {len(c2)}"]
    lines += [row(w, ne[w], oe.get(w)) for w in c2] + [""]
    lines += [f"== starts on one line and not on the other: {len(noboot)}"] + [row(w, ne[w], oe[w], notes=False) for w in noboot] + [""]
    lines += [f"== K-6/IO-1 decide differently on the two lines: {len(decided)}"]
    lines += [f"  {w}: real line {','.join(ne[w]['rejected_by']) or '-'}, E-044 line {','.join(oe[w]['rejected_by']) or '-'}" for w in decided] + [""]
    lines += [f"== words of the real-line run that E-044 did not boot: {len(new_only)}"]
    lines += [f"  {w}{' [+]' if ne[w]['extra'] else ''}: " + ("does not start" if ne[w]["noboot"] else
                                                            "loses" if ne[w]["loss"] else "unranked change" if ne[w]["unranked"] else
                                                            "stricter" if ne[w]["gain"] else "no visible effect")
              + f", K-6/IO-1 {','.join(ne[w]['rejected_by']) or '-'}" for w in new_only] + [""]
    return lines


def main() -> int:
    global FIXTURE
    ap = argparse.ArgumentParser()
    ap.add_argument("new", nargs="*", type=Path)
    ap.add_argument("--old-dir", type=Path, default=OLD_DIR)
    ap.add_argument("--fixture", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    FIXTURE = a.fixture or FIXTURE
    news = a.new or sorted(HERE.glob("real-line-*.json"))
    if not news:
        print("no results of the real-line sweep given or found next to this script", file=sys.stderr)
        return 2
    fix = fixture()
    lines = [f"# compare.py: the real-line sweep against E-044 (fixture: {FIXTURE.relative_to(REPO) if FIXTURE else 'none'})", ""]
    for p in news:
        lines += compare(p, a.old_dir, fix)
    text = "\n".join(lines) + "\n"
    if a.out:
        a.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
