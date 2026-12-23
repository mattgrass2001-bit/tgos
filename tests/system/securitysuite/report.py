"""Machine-readable (security-report.json) and Markdown (security-report.md) reports from results/*.json."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

ORDER = {"positive": 0, "negative": 1, "not_executable": 2}
FINDING_PREFIXES = ("FINDING", "IMPACT", "Lab observation", "Observed")

# Defects in src/tgos found while building/running this suite, fixed minimally with unit tests
# (tests/system/test_suite_regressions.py). Kept here so every report states which fixes it relies on.
SRC_FIXES = [
    {"id": "FIX-1", "test": "N-09h", "file": "src/tgos/verifier/service.py",
     "defect": "verify_result_signature() checked a result only against the public key embedded in the result, so an "
               "edited result re-signed with an attacker key verified ('tgos verify-result' prints 'signature valid').",
     "fix": "optional expected_public_key parameter pins the verifier key (backward compatible). The CLI side was done "
            "in parallel verifier work: `tgos verify-result --public-key KEY` (or VERIFIER_PUBLIC_KEY) now rejects both "
            "N-09h forgeries and reports unpinned checks as UNAUTHENTICATED (manual check on this run's files: "
            "evidence/M6/N-09h/cli-pinned-key-check.txt)."},
    {"id": "FIX-2", "test": "N-09c", "file": "src/tgos/policy/checks.py, src/tgos/verifier/service.py",
     "defect": "When the event log was not bound to the TPM (quote/PCR replay mismatch) every other 'measured' check was "
               "still evaluated on the unbound, attester-supplied log and could report 'pass (measured)' - e.g. K-3/K-4 "
               "pass on a forged command line (the verdict was already not_met via MB-1/TPM-1).",
     "fix": "measured-basis checks (and MB-3) derived from an unbound log are reported 'unknown' with an UNVERIFIED prefix."},
    {"id": "FIX-3", "test": "(code review while adding FIX-2)", "file": "src/tgos/policy/checks.py",
     "defect": "eac_v2_verdict() ignored 'unknown' EAC v2 checks, so a requirement that could not be evaluated (e.g. K-5 "
               "with an unreadable LSM list) still produced 'met'.",
     "fix": "unknown EAC v2 checks make the verdict not_met and are listed in a new 'unverified' field."},
    {"id": "FIX-4", "test": "N-04", "file": "src/tgos/policy/checks.py",
     "defect": "K-3's detail attributed any runtime lockdown without an explicit measured lockdown= to 'Secure Boot "
               "auto-lockdown'; with 'lockdown=integrity ... lockdown=none' the kernel keeps [integrity] from the first "
               "value (it rejects 'none' as a malformed early option), so the message was wrong (status was right).",
     "fix": "wording only: 'active only implicitly (not requested by the last lockdown= value ...)'."},
    {"id": "FIX-5", "test": "N-09i (before-fix run: evidence/M6/before-fix/)", "file": "src/tgos/policy/checks.py",
     "defect": "IO-1 required intel_iommu=on on the measured command line only when the ATTESTER-REPORTED CPU vendor was "
               "GenuineIntel. An Intel boot without intel_iommu=on (VT-d left off by the Fedora/Bazzite kernel default) "
               "whose attester claimed 'AuthenticAMD' plus DMA-translated IOMMU groups was appraised met_on_virtual_tpm "
               "by the remote verifier - a full bypass of EAC v2 requirement 5 by a lying attester.",
     "fix": "in remote attestation intel_iommu=on is required whatever vendor is claimed (harmless on AMD; the TGOS "
            "protected entry always carries it); local evaluation keeps the vendor-specific rule."},
    {"id": "FIX-6", "test": "N-09j (before-fix run: evidence/M6/before-fix/)", "file": "src/tgos/policy/checks.py",
     "defect": "IO-1's handheld exemption (EAC v2 requires the IOMMU on non-handheld devices) was granted from the "
               "ATTESTER-REPORTED SMBIOS chassis type. A measured iommu.passthrough=1 boot whose attester claimed a "
               "tablet chassis (0x1E) got IO-1 'n/a' and was appraised met_on_virtual_tpm.",
     "fix": "in remote attestation the exemption is only granted by an explicit verifier-side policy "
            "(EvalContext.treat_as_handheld), never by attester data; IO-1 then fails and says why. Local evaluation "
            "keeps the exemption."},
]


CHECK_RE = re.compile(r"\b(TPM-1|MB-[1-3]|SB-[1-4]|K-[1-9]|IO-[12]|PM-1|CPU-1|VIRT-1)\b")
OTHER_CATCHERS = (("verifier protocol: request refused (HTTP 400)", "verifier refused"),
                  ("quote check: signature invalid for the session's AK", "quote signature does not verify"),
                  ("quote check: nonce (extraData) mismatch - stale / replayed", "nonce (extraData) mismatch"),
                  ("quote check: required PCRs not covered", "does not cover required PCRs"),
                  ("quote check: PCR digest differs from the event-log replay", "PCR digest in quote does not match"),
                  ("TPM: refused to load / activate (wrong key binding)", "TPM refused"),
                  ("kernel runtime enforcement refused the action", "kernel refused"),
                  ("attestation impossible (no TPM)", "attestation impossible"),
                  ("Ed25519 result signature / pinned verifier key", "Ed25519"),
                  ("security dashboard (local view)", "dashboard:"))


def coverage(results: list[dict]) -> dict:
    """Which check (or other component) caught which negative test - from each result's caught_by."""
    cov: dict[str, set] = {}
    for r in results:
        if r["category"] != "negative" or r["outcome"] != "PASS":
            continue
        for c in r.get("caught_by") or []:
            if c.startswith("(impact") or "ALLOWED" in c:
                continue
            for cid in set(CHECK_RE.findall(c.split("(quote:")[0])):
                cov.setdefault(cid, set()).add(r["id"])
            for label, needle in OTHER_CATCHERS:
                if needle in c:
                    cov.setdefault(label, set()).add(r["id"])
    main = ("TPM-1", "MB-1", "MB-2", "MB-3", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "K-6", "IO-1")
    order = ([c for c in main if c in cov] + sorted(k for k in cov if CHECK_RE.fullmatch(k) and k not in main)
             + sorted(k for k in cov if not CHECK_RE.fullmatch(k)))
    return {k: sorted(cov[k]) for k in order}


def _key(r: dict):
    return (ORDER.get(r["category"], 9), r["id"].replace("S-", "Z-"))


def load_results(out: Path) -> list[dict]:
    res = [json.loads(p.read_text()) for p in sorted((out / "results").glob("*.json"))]
    return sorted(res, key=_key)


def build(out: Path, meta: dict) -> dict:
    results = load_results(out)
    counts: dict[str, int] = {}
    for r in results:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    findings = [f"{r['id']}: {n}" for r in results for n in r.get("notes") or [] if n.startswith(FINDING_PREFIXES)]
    findings += [f"{r['id']}: {r['outcome']} - {'; '.join(r.get('notes') or [])}" for r in results if r["outcome"] == "FAIL"]
    meta = dict(meta, findings=findings, src_fixes=SRC_FIXES, coverage=coverage(results))
    report = {
        "format": "tgos-security-report/1",
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "hardware": "VIRTUAL",
        "virtual_hardware_note": ("Every executed test ran on VIRTUAL hardware: QEMU/KVM + OVMF (Secure Boot) + swtpm vTPM "
                                  "(EK certificate from the lab CA) + emulated Intel VT-d. Results validate the software path "
                                  "only and do not establish physical platform trust."),
        "verifier_disclaimer": ("Attestation verdicts come from the TGOS DEVELOPMENT verifier; they are not decisions of "
                                "Epic Games / Easy Anti-Cheat or any other anti-cheat vendor."),
        **meta,
        "summary": {"total": len(results), **counts,
                    "positive": sum(1 for r in results if r["category"] == "positive"),
                    "negative": sum(1 for r in results if r["category"] == "negative"),
                    "not_executable": sum(1 for r in results if r["category"] == "not_executable")},
        "tests": results,
    }
    (out / "security-report.json").write_text(json.dumps(report, indent=2) + "\n")
    try:
        base = out.resolve().relative_to(REPO.resolve()).as_posix()
    except ValueError:
        base = None
    (out / "security-report.md").write_text(markdown(report, base))
    return report


def _cell(text: str, limit: int = 220) -> str:
    t = " ".join(str(text).split()).replace("|", "\\|")
    return t if len(t) <= limit else t[:limit - 1] + "…"


def markdown(rep: dict, base: str | None = "evidence/M6") -> str:
    global _BASE
    _BASE = base
    L = []
    s = rep["summary"]
    tgt = rep.get("target", {})
    L.append("# TGOS security validation suite (M6) - report\n")
    L.append(f"Generated {rep['generated_at']} · target adapter **{tgt.get('adapter')}** · VM `{tgt.get('vm')}` · "
             f"kernel `{tgt.get('kernel')}`\n")
    L.append(f"> **{rep['hardware']} HARDWARE.** {rep['virtual_hardware_note']}  \n> {rep['verifier_disclaimer']}\n")
    L.append("Outcome semantics: **PASS** = the security property held (positive: accepted; negative: rejected/refused "
             "as required) · **FAIL** = property violated (finding) · **NOT_EXECUTABLE** = cannot be run in this lab · "
             "**ERROR** = harness/precondition problem (property not tested).\n")
    L.append(f"**Summary:** {s['total']} tests - " + ", ".join(f"{k}: {s[k]}" for k in ("PASS", "FAIL", "ERROR", "NOT_EXECUTABLE") if k in s)
             + f" (positive {s['positive']}, negative {s['negative']}, not executable {s['not_executable']})\n")
    if rep.get("verifier"):
        L.append(f"Verifier: `{rep['verifier'].get('url')}` (lab), Ed25519 key `{rep['verifier'].get('public_key')}`\n")
    fs = rep.get("final_state_after_revert") or rep.get("final_state")
    if fs:
        L.append(f"Final VM state after the run: `{json.dumps(fs)}`\n")
    L.append("## Results\n")
    L.append("| ID | Test | Phase / precondition | Expected | Outcome | Caught by | Evidence |")
    L.append("|---|---|---|---|---|---|---|")
    for r in rep["tests"]:
        pre = r.get("precondition") or {}
        pre_s = ", ".join(f"{k}={v if not isinstance(v, list) else ' '.join(v)}" for k, v in pre.items()) if pre else "-"
        ev = r.get("evidence") or []
        main_ev = [e for e in ev if "/phases/" not in e][:2] or ev[:1]
        L.append(f"| {r['id']} | {_cell(r['title'], 90)} | {_cell(r['phase'] + ': ' + pre_s, 120)} | {_cell(r['expected'], 160)} | "
                 f"**{r['outcome']}** | {_cell('; '.join(r.get('caught_by') or []) or '-', 200)} | "
                 + " ".join(f"[{Path(e).name}]({_rel(e)})" for e in main_ev) + " |")
    L.append("")
    if rep.get("coverage"):
        L.append("## Which check or component caught which manipulation\n")
        L.append("Negative tests that passed, grouped by what rejected them (from each result's `caught_by`).\n")
        L.append("| Check / component | Negative tests it rejected |")
        L.append("|---|---|")
        for k, ids in rep["coverage"].items():
            L.append(f"| {k} | {', '.join(ids)} |")
        L.append("")
    if rep.get("findings"):
        L.append("## Findings and observations\n")
        for f in rep["findings"]:
            L.append(f"- {_cell(f, 900)}")
        L.append("")
    if rep.get("src_fixes"):
        L.append("## src/tgos fixes made for this suite (unit tests: tests/system/test_suite_regressions.py)\n")
        for f in rep["src_fixes"]:
            L.append(f"- **{f['id']}** ({f['test']}; `{f['file']}`): {f['defect']} **Fix:** {f['fix']}")
        L.append("")
    L.append("## Details\n")
    for r in rep["tests"]:
        if r["category"] == "not_executable":
            continue
        L.append(f"### {r['id']} - {r['title']}  ({r['outcome']})\n")
        L.append(f"- **Requirement:** {r['requirement']}")
        L.append(f"- **Precondition (declared):** `{json.dumps(r.get('precondition'))}`")
        po = r.get("precondition_observed") or {}
        if po:
            L.append(f"- **Precondition (observed in guest):** kernel `{po.get('kernel')}`, SecureBoot efivar "
                     f"`{po.get('secureboot_efivar')}`, TPM `{po.get('tpm_dev')}`, DMAR `{po.get('dmar_table')}`, "
                     f"IOMMU groups `{po.get('iommu_groups')}` `{po.get('iommu_types')}`, lockdown `{po.get('lockdown')}`")
            L.append(f"- **/proc/cmdline:** `{po.get('cmdline')}`")
            if po.get("measured_kernel_cmdline") is not None:
                L.append(f"- **Measured kernel_cmdline (PCR 8 event):** `{po.get('measured_kernel_cmdline')}`")
            if po.get("transition"):
                L.append(f"- **Boot transition:** {po.get('transition')}")
        L.append(f"- **Action:** {r['action']}")
        L.append(f"- **Expected:** {r['expected']}")
        L.append(f"- **Observed:** {_observed_text(r)}")
        L.append(f"- **Caught by:** {'; '.join(r.get('caught_by') or []) or '-'}")
        if r.get("notes"):
            L.append("- **Notes:** " + " / ".join(_cell(n, 600) for n in r["notes"]))
        L.append("- **Evidence:** " + ", ".join(f"[{e}]({_rel(e)})" for e in r.get("evidence") or []))
        L.append("")
    L.append("## Not executable in this lab\n")
    for r in rep["tests"]:
        if r["category"] == "not_executable":
            L.append(f"- **{r['id']} {r['title']}** ({r['requirement']}): {' '.join(r.get('notes') or [])}")
    L.append("")
    return "\n".join(L) + "\n"


_BASE: str | None = "evidence/M6"


def _rel(path: str) -> str:
    """Link from the report's directory to an evidence file (evidence paths are repo-relative when inside the repo)."""
    if os.path.isabs(path) or _BASE is None:
        return Path(path).as_posix()
    return Path(os.path.relpath(path, _BASE)).as_posix()


def _observed_text(r: dict) -> str:
    o = r.get("observed") or {}
    bits = []
    for ch in ("local", "remote"):
        if isinstance(o.get(ch), dict) and o[ch].get("verdict") is not None:
            v = o[ch]
            bits.append(f"{ch}: verdict `{v['verdict']}`, failing {v.get('failing_all')}" +
                        (f", warn {v.get('warnings')}" if v.get("warnings") else "") +
                        (f", signature {v['signature']}" if v.get("signature") else ""))
        elif isinstance(o.get(ch), dict) and o[ch]:
            bits.append(f"{ch}: {_cell(json.dumps(o[ch]), 300)}")
    if "steps" in o:
        for st in o["steps"]:
            if st.get("http_status") is None and "rc" not in st:
                continue
            desc = f"HTTP {st['http_status']}" if st.get("http_status") is not None else f"TPM rc={st.get('rc')}"
            if st.get("verdict"):
                desc += f" verdict `{st['verdict']}` failing {st.get('failing_checks')}"
                if st.get("quote_problems"):
                    desc += f" quote: {st['quote_problems']}"
            elif st.get("verifier_response"):
                desc += f" {_cell(json.dumps(st['verifier_response']), 160)}"
            if st.get("stderr"):
                desc += f" ({_cell(st['stderr'], 140)})"
            bits.append(f"{st['step']}: {desc}")
    if "probes" in o:
        bits.append("; ".join(f"{k}: {v['outcome']}{(' ' + v['errno']) if v.get('errno') else ''}" for k, v in o["probes"].items()))
    for k, v in o.items():
        if k not in ("local", "remote", "steps", "probes", "context"):
            bits.append(f"{k}: {_cell(json.dumps(v), 400)}")
    return " · ".join(bits) or "-"
