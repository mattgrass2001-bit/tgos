#!/usr/bin/env python3
"""Turns the parameter sweeps (param_sweep.py) into a judgement, asking the REAL policy code at report time (not the sweep's own idea of a
protection). It does four things, all VIRTUAL:

  fixture   writes tests/fixtures/kernel/param-effects-<kernel>.tsv for the NEW kernel: every word that changed a protection STATE in the sweep,
            with 'rejected' (cs.appraise rejects the protected line that carries it) or 'accepted: <reason>'. A word that changes a state, is not
            rejected, and matches no reason STOPS the run as a finding - that is how a policy gap (nolapic in round 4c) shows up.
  compare   writes compare-<old>-<new>.txt: every word whose whole recorded effect differs between the two kernels, every word that is new, and
            every word that loses a protection of Epic's list yet keeps a 'met' verdict (each must carry a reason or be counted by a rule).
  validate  checks the OLD kernel's sweep against the committed E-058 fixture: every word E-058 listed is judged the same way (rejected/accepted)
            by this run, and every word E-058 rejected the policy still rejects. The probe here reads more states than E-058's, so the match is on
            the verdict, not byte-for-byte.

  tables    (--old-table, in place of validate and compare when the old kernel was not swept again) writes compare-<old>-<new>.txt from the old
            kernel's committed table: words that change a protection state for one kernel only, and words judged otherwise. The processors of the two
            sweeps may differ, so a word that touches only CPU mitigations says so.

usage (lab, repository root):  python3 -B evidence/fixes/real-pc/kernel/report.py SWEEP_DIR --new 739 --old-table 7.3.6-ogc4.1.fc45.x86_64
usage with both sweeps:  python3 -B evidence/fixes/real-pc/kernel/report.py SWEEP_DIR  [--old 7.3.5-ogc3.1.fc45.x86_64] [--new 7.3.6-ogc4.1.fc45.x86_64]
SWEEP_DIR holds sweep-<735|736>-<intel|amd>-<bios|efi>.json. The fixture and the comparison are made from the bios sweeps (both IOMMU types); the efi
sweeps, if present, are folded into the cross-kernel comparison so a word that only shows an effect under UEFI/Secure Boot/TPM is compared too.
"""
import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]
import test_cmdline_semantics as cs  # noqa: E402

PROTECTED = cs.STOCK_ARGV + cs.PROTECTED
ALWAYS = set(cs.appraise(PROTECTED, "remote")[2]["failing"])      # what fails without any extra word: K-10, because no release has this test line's kernel
FIX = REPO / "tests/fixtures/kernel"

# A word is 'accepted' only if it loses no protection of Epic's list. Each rule says why the change the sweep saw is not such a loss. Order matters:
# the first match wins. A change the policy rejects never reaches this table. Keep the E-058 wording where it already covered the case.
LOG_NOISE = ("nothing is lost: the word fills the kernel log, and lines the sweep looks for fall out of its buffer; IOMMU groups and CPU flags, "
             "which are not read from the log, are unchanged (evidence/fixes/round4c/lead/log_overflow_check.txt)")
CONSOLE_NOISE = "nothing is lost: kernel messages appear between the state lines on the console"
FEWER_CPUS = "fewer CPUs for the init; IOMMU, interrupt remapping and every other state stay as they were"
NOT_EPIC_HARDENING = ("a sysctl of TGOS's own hardening, not one of Epic's twelve; the protected line sets it, root could set it again at runtime "
                      "(threat model R), and the status page reports the value in force - K-6 does not gate on it (D-006, D-009)")
NAME_REASON = {
    "debug-alternative": LOG_NOISE, "early_ioremap_debug": LOG_NOISE,
    "debug": CONSOLE_NOISE, "ignore_loglevel": CONSOLE_NOISE,
    "debugfs": "stricter than the default: debugfs is closed",
    "page_poison": "ends init_on_alloc, but the page allocator then overwrites and checks every freed page itself (K6_REVIEWED)",
    "pci": "the kernel finds no PCI device at all: no disk, no graphics and no network, so TGOS does not start with it",
    "selinux": "SELinux is missing, which K-6 or K-7 reports and D-009 does not count; lockdown and bpf (K-3, K-5) stay active",
    "enforcing": "puts SELinux in enforcing mode (stricter); SELinux is not one of Epic's twelve (D-009)",
    "ima_tcb": "loads an extra IMA measurement policy, so MORE is measured, not less; IMA appraisal is not a gating check (K6_ADVISORY)",
    "ima_policy": "loads an extra IMA measurement policy, so MORE is measured, not less; IMA appraisal is not a gating check (K6_ADVISORY)",
    "ima_hash": "a stronger IMA hash than the sha256 baseline; D-007 (measured.py) judges IMA sealing on the real line, and ima_hash=sha1/md5 (weaker) is its concern",
    "nomodule": "disables ALL module loading (stricter): an unsigned module is refused with EPERM and signed modules cannot load either",
    "test_suspend": "a sweep artifact, not a real effect: test_suspend runs a suspend/resume self-test, and under the parallel sweep ONE resume came "
                    "back with a truncated command line (/proc/cmdline=console=ttyS0); a clean isolated boot changes no protection "
                    "(evidence/fixes/real-pc/kernel/test_suspend-oneboot.txt)",
}
WORD_REASON = {
    "vmscape=force": "tells the kernel to treat a CPU that does not have the VMSCAPE flaw as if it had it. A CPU with IBPB then gets the mitigation; one without IBPB is "
                     "called 'Vulnerable', to a flaw it does not have. Without the word both say 'Not affected', so no protection that was there is lost",
    "spec_rstack_overflow=ibpb": "the strongest setting for a CPU that has the microcode for it. Without that microcode the kernel does nothing in its place, but there it "
                                 "says 'Vulnerable' without the word too, and the words that keep microcode away are counted (microcode_findings)",
}
PREFIX_REASON = {           # sysctls of TGOS's own hardening (dot and slash spellings), judged not-Epic
    "sysctl.kernel.yama.ptrace_scope": NOT_EPIC_HARDENING, "sysctl/kernel/yama/ptrace_scope": NOT_EPIC_HARDENING,
    "sysctl.kernel.kptr_restrict": NOT_EPIC_HARDENING, "sysctl/kernel/kptr_restrict": NOT_EPIC_HARDENING,
    "sysctl.kernel.dmesg_restrict": NOT_EPIC_HARDENING, "sysctl/kernel/dmesg_restrict": NOT_EPIC_HARDENING,
    "sysctl.kernel.perf_event_paranoid": NOT_EPIC_HARDENING, "sysctl/kernel/perf_event_paranoid": NOT_EPIC_HARDENING,
    "ipe.enforce": "IPE is not one of Epic's twelve and no gating check rests on it (like SELinux); ipe.enforce=0 turns off only IPE's own enforcement",
    "ipe.success_audit": "only turns IPE success auditing on (more logging, no protection lost)",
}


def load(d: Path) -> dict:
    out = {}
    for p in sorted(d.glob("sweep-*.json")):
        _, kern, iommu, fw = p.stem.split("-", 3) if p.stem.count("-") >= 3 else (*p.stem.split("-"), "bios")
        out[(kern, iommu, fw.replace(".json", ""))] = json.loads(p.read_text())
    return out


def release(sweeps: dict, kern: str) -> str:
    """The full release string (e.g. 7.3.6-ogc4.1.fc45.x86_64) for a short sweep key (735/736), from any of that kernel's sweep heads."""
    for (k, _, _), d in sweeps.items():
        if k == kern:
            return d["head"]["kernel"]
    return kern


def state_text(sweeps: dict, kern: str, word: str, fw: str = "bios") -> str | None:
    """E-058's 'what changed' for one word: 'intel: k: base -> v, ... | amd: ...'; None if no protection STATE changed on either IOMMU."""
    parts, any_state = [], False
    for iommu in ("intel", "amd"):
        d = sweeps.get((kern, iommu, fw))
        if not d:
            continue
        row = next((r for r in d["rows"] if r["word"] == word), None)
        df = (row or {}).get("diff", {})
        if "noboot" in df:
            parts.append(f"{iommu}: does not start")
            continue
        st = df.get("state", {})
        if st:
            any_state = True
            base = {**d["baseline"]["S"], **row.get("base", {})}         # "base": a part of the sweep that ran on another processor
            parts.append(f"{iommu}: " + ", ".join(f"{k}: {base.get(k) or '-'} -> {v or '-'}" for k, v in sorted(st.items())))
    return re.sub(r"\s+", " ", " | ".join(parts))[:400] if any_state else None


def words_with_state(sweeps: dict, kern: str, fw: str = "bios") -> list[str]:
    seen = {}
    for iommu in ("intel", "amd"):
        d = sweeps.get((kern, iommu, fw))
        if d:
            for r in d["rows"]:
                if r.get("diff", {}).get("state"):
                    seen[r["word"]] = r["origin"]
    return sorted(seen)


def reason(word: str) -> str | None:
    base = word.split("=", 1)[0]
    if word in WORD_REASON:
        return WORD_REASON[word]
    if base in NAME_REASON:
        return NAME_REASON[base]
    for pre, why in PREFIX_REASON.items():
        if base == pre:
            return why
    return None


MITIGATION_OK = "selects a different CPU mitigation that is still active (not 'Vulnerable'); mitigations off is what cpu_mitigation_findings counts"
LSM_OK = ("keeps lockdown and bpf (K-3, K-5) active; the LSMs it drops (selinux/yama/landlock/ipe/integrity) are not among Epic's twelve and are "
          "reported by K-6/K-7 (D-009)")


def per_state(key: str, val: str) -> str | None:
    """Why a change of ONE protection state loses no protection of Epic's list, or None if it might."""
    if key == "cpus":
        return FEWER_CPUS
    if key.startswith(("vuln_", "cpu_")) and str(val).startswith(("Mitigation", "Not affected", "yes")):
        return MITIGATION_OK
    return None


def classify(sweeps: dict, kern: str, word: str) -> tuple[str, str]:
    """(fixture-verdict, text). 'rejected' / 'accepted: <reason>' / 'FINDING: <why>'."""
    text = state_text(sweeps, kern, word) or ""
    if set(cs.appraise(PROTECTED + [word], "remote")[2]["failing"]) - ALWAYS:
        return "rejected", text
    if reason(word):                                              # a reason for the whole word (name, sysctl prefix, lsm)
        return f"accepted: {reason(word)}", text
    if word.startswith("lsm="):
        return f"accepted: {LSM_OK}", text
    # otherwise every protection state it changed must be explainable on its own (so new combinations on the new kernel stay covered)
    # as pairs, not as a dictionary: where both machines change the same state, the second one's value must not hide the first one's
    changed = [(k, v) for iommu in ("intel", "amd") if (d := sweeps.get((kern, iommu, "bios")))
               for r in d["rows"] if r["word"] == word for k, v in r.get("diff", {}).get("state", {}).items()]
    reasons = {per_state(k, v) for k, v in changed}
    if changed and None not in reasons:
        return "accepted: " + "; ".join(sorted(r for r in reasons if r)), text
    return f"FINDING: a protection state changes, the policy does not reject {word}, and no reason matches", text


def build_fixture(sweeps: dict, kern: str) -> int:
    rows, findings = [], []
    for w in words_with_state(sweeps, kern):
        if w.split("=", 1)[0] == "test_suspend":                       # a sweep artifact, excluded from the fixture; recorded in the comparison log
            continue
        verdict, text = classify(sweeps, kern, w)
        (findings if verdict.startswith("FINDING") else rows).append((w, text, verdict))
    if findings:
        print("FINDINGS (a protection state changes, nothing rejects the word, no reason):")
        for w, text, v in findings:
            print(f"  {w}\t{text}\t{v}")
        return 1
    rel = release(sweeps, kern)
    head = [f"# Every kernel parameter that changed a protection of the booted TGOS kernel ({rel}, VIRTUAL hardware: emulated VT-d and AMD-Vi).",
            "# From evidence/fixes/real-pc/kernel/param_sweep.py (one boot per word per IOMMU type), judged by report.py there with the real policy",
            "# (cs.appraise). test_suspend is left out as a sweep artifact (a clean boot changes nothing: see the evidence README).",
            "# word<TAB>what changed<TAB>rejected (by a gating check, on the measured protected line) or accepted: reason"]
    out = FIX / f"param-effects-{rel}.tsv"
    out.write_text("\n".join(head + ["\t".join(r) for r in sorted(rows)]) + "\n", encoding="utf-8")
    print(f"{out.name}: {len(rows)} words, {sum(r[2] == 'rejected' for r in rows)} rejected, {sum(r[2].startswith('accepted') for r in rows)} accepted")
    return 0


def validate(sweeps: dict, old: str) -> int:
    """Every word the committed E-058 fixture lists is judged the same way (rejected/accepted) by the OLD kernel's sweep now."""
    committed = FIX / "param-effects-7.3.5-ogc3.1.fc45.x86_64.tsv"
    e058 = {ln.split("\t")[0]: ln.split("\t")[2] for ln in committed.read_text().splitlines() if ln and not ln.startswith("#")}
    seen = {w: None for w in words_with_state(sweeps, old)}
    bad = []
    for w, want in e058.items():
        got = classify(sweeps, old, w)[0]
        want_rej, got_rej = want == "rejected", got == "rejected"
        if want_rej != got_rej:
            bad.append((w, f"E-058={want!r} now={got!r}"))
    only_now = sorted(set(seen) - set(e058) - {"test_suspend"})
    print(f"validate: E-058 lists {len(e058)} words; this run agrees on rejected/accepted for {len(e058) - len(bad)}/{len(e058)}.")
    if bad:
        print("  DISAGREEMENTS:")
        for w, d in bad:
            print(f"    {w}: {d}")
    print(f"  words this richer probe newly flags (not in E-058, extra states): {len(only_now)}")
    return 1 if bad else 0


def compare(sweeps: dict, old: str, new: str) -> int:
    """compare-<old>-<new>.txt: every word whose whole recorded effect differs between the kernels, every new word, every word that loses an Epic
    protection and still gets 'met'."""
    lines = [f"# 7.3.5 vs 7.3.6 (param_sweep.py, same probe both sides). old={old} new={new}.", ""]
    fws = sorted({fw for _, _, fw in sweeps})
    wk = {}
    for kern in (old, new):
        for iommu in ("intel", "amd"):
            for fw in fws:
                d = sweeps.get((kern, iommu, fw))
                if d:
                    for r in d["rows"]:
                        wk.setdefault((iommu, fw, r["word"]), {})[kern] = r.get("diff", {})
    old_words = {w for (_, _, w), v in wk.items() if old in v}
    new_words = {w for (_, _, w), v in wk.items() if new in v}
    lines.append(f"## words present only for one kernel\nonly in {old}: {sorted(old_words - new_words) or 'none'}\nonly in {new}: {sorted(new_words - old_words) or 'none'}\n")
    differ = {}
    for (iommu, fw, w), v in sorted(wk.items()):
        if old in v and new in v and norm(v[old]) != norm(v[new]):
            differ.setdefault(w, []).append(f"{iommu}/{fw}")
    lines.append(f"## words whose recorded effect differs between the kernels ({len(differ)})")
    for w in sorted(differ):
        lines.append(f"  {w}  [{', '.join(differ[w])}]")
        for kern in (old, new):
            for iommu in ("intel", "amd"):
                for fw in fws:
                    dd = wk.get((iommu, fw, w), {}).get(kern)
                    if dd is not None:
                        n = norm(dd)
                        what = "does not reach the probe" if n.get("noboot") else \
                            (", ".join(f"{k}={v}" for k, v in sorted(n["state"].items())) or "boots, no protection-state change")
                        lines.append(f"      {kern} {iommu}/{fw}: {what}")
    # words that lose an Epic protection yet keep 'met'
    lines.append("\n## words that change a protection STATE on the new kernel but keep a 'met' verdict (each needs a reason/rule)")
    for w in words_with_state(sweeps, new):
        v, text = classify(sweeps, new, w)
        if v.startswith("accepted"):
            lines.append(f"  {w}: {v[10:]}")
    out = REPO / "evidence/fixes/real-pc/kernel" / f"compare-{release(sweeps, old)}-{release(sweeps, new)}.txt"
    out.write_text("\n".join(lines) + "\n")
    print(f"{out.name}: {len(differ)} words differ between the kernels")
    return 0


def tables(sweeps: dict, old: str, new: str) -> int:
    """compare-<old>-<new>.txt from the old kernel's committed table and the new kernel's sweep. 1 if a word that the old table rejects is not
    rejected now, or the other way round."""
    was = {ln.split("\t")[0]: ln.split("\t")[1:] for ln in (FIX / f"param-effects-{old}.tsv").read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")}
    now = {w: classify(sweeps, new, w)[::-1] for w in words_with_state(sweeps, new) if w.split("=", 1)[0] != "test_suspend"}
    cpus = {fam: sorted({r.get("base", d["baseline"]["S"]).get("vuln_spectre_v2", "") for r in d["rows"]}) for (k, fam, fw), d in sweeps.items() if k == new and fw == "bios"}
    only_cpu = lambda text: all(k.startswith(("cpu_", "vuln_")) for k in re.findall(r"(\w+): ", re.sub(r"\b(?:intel|amd): ", "", text)) if "_" in k)  # noqa: E731
    judged = sorted(w for w in was.keys() & now.keys() if (was[w][1] == "rejected") != (now[w][1] == "rejected"))
    lines = [f"# The parameter tables of {old} (committed) and {release(sweeps, new)} (param_sweep.py on GitHub's machines, VIRTUAL), made by report.py.",
             f"# {len(was)} words changed a protection state on the old kernel, {len(now)} on the new one, {len(was.keys() & now.keys())} on both.",
             "# The processors of the new sweep, by the kernel's words about Spectre v2 without an extra word:",
             *(f"#   {fam}: {' / '.join(c)}" for fam, c in sorted(cpus.items())), ""]
    for title, a, b in ((f"only on {old}", was, now), (f"only on {release(sweeps, new)}", now, was)):
        rows = sorted(a.keys() - b.keys())
        lines += [f"## words that change a protection state {title} ({len(rows)})",
                  *(f"  {w}\t{'CPU mitigations only' if only_cpu(a[w][0]) else 'OTHER STATES'}\t{a[w][0]}\t{a[w][1]}" for w in rows), ""]
    lines += [f"## words judged otherwise ({len(judged)})", *(f"  {w}\t{was[w][1]}\t{now[w][1]}" for w in judged)]
    out = REPO / "evidence/fixes/real-pc/kernel" / f"compare-{old}-{release(sweeps, new)}.txt"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"{out.name}: {lines[1][2:]} {len(judged)} judged otherwise")
    return 1 if judged else 0


def norm(diff: dict) -> dict:
    """The parts of a diff that are stable enough to compare between kernels: the protection states and whether it booted (not line numbers, not
    the log text, not sysctl/parameter values that carry addresses or counters)."""
    if "noboot" in diff:
        return {"noboot": True}
    return {"state": diff.get("state", {})}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", type=Path)
    ap.add_argument("--old", default="735")
    ap.add_argument("--new", default="736")
    ap.add_argument("--old-table", metavar="KERNEL", help="compare with this kernel's committed table instead of a second sweep")
    a = ap.parse_args()
    sweeps = load(a.dir)
    present = sorted({k for k in sweeps})
    print("sweeps:", present)
    if a.old_table:
        return build_fixture(sweeps, a.new) or tables(sweeps, a.old_table, a.new)
    rc = validate(sweeps, a.old)
    rc |= build_fixture(sweeps, a.new)
    rc |= compare(sweeps, a.old, a.new)
    return rc


if __name__ == "__main__":
    sys.exit(main())
