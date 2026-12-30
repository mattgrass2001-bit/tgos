"""TGOS security validation suite: phases (boot configurations) and test cases.

Every test records: precondition (declared firmware/VM configuration + boot entry, and what the guest actually
reported after booting), action, expected outcome, observed outcome, which check/component caught it, and the
evidence files it wrote. Outcome values:
  PASS            the security property held (positive test: accepted; negative test: rejected/refused as required)
  FAIL            the property did NOT hold (a real finding)
  NOT_EXECUTABLE  cannot be executed in this lab (reason given; never faked)
  ERROR           harness/precondition problem - the property was not tested
All results come from VIRTUAL hardware (OVMF + swtpm vTPM + emulated VT-d); they do not establish physical trust.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .lab import LAB_ROOT, Lab, LabError, ensure_verifier, log

EAC_V2 = ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")
# D-009 (round 4): the verdict also counts K-6 (measured command-line integrity) and, on TGOS protected boots, PM-2 (runtime
# enforcement). PM-2 needs the units of the TGOS image; the classic Fedora prototype carries only the parameters, so there
# PM-2 fails by design and P-01/P-02 cannot pass with tgos 0.1.2 or later.
COUNTED_BY_TGOS = ("K-6", "PM-2")
VERIFIER_AUDIT = Path(os.environ.get("VERIFIER_STATE", LAB_ROOT / "verifier")) / "audit.jsonl"      # as lab/verifier-start.sh starts it
GUEST_DIR = "/var/tmp/tgos-suite"
GUEST_OUT = f"{GUEST_DIR}/out"
ROGUE_GUID = "4d4f4b5f-5447-4f53-8000-524f47554521"
ROGUE_CN = "TGOS suite rogue MOK (self-made test CA, NOT well-known)"
VIRTUAL_NOTE = "VIRTUAL hardware (OVMF, swtpm vTPM, emulated VT-d): validates the software path only, not physical platform trust."


@dataclass
class Result:
    id: str
    title: str
    category: str                 # positive | negative | not_executable
    requirement: str
    phase: str
    precondition: dict
    action: str
    expected: str
    outcome: str = "ERROR"
    observed: dict = field(default_factory=dict)
    caught_by: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    started: str = ""
    duration_s: float = 0.0
    precondition_observed: dict = field(default_factory=dict)


@dataclass
class Phase:
    id: str
    title: str
    mode: str
    sb: str = "on"
    tpm: str = "on"
    iommu: str = "on"
    extra_kargs: tuple = ()
    vars: str = ""
    tests: tuple = ()
    drop_kargs: tuple = ()

    def declared(self) -> dict:
        d = {"boot_mode": self.mode, "secure_boot": self.sb, "vtpm": self.tpm, "viommu": self.iommu}
        if self.extra_kargs:
            d["extra_kernel_parameters"] = list(self.extra_kargs)
        if self.drop_kargs:
            d["removed_kernel_parameters"] = list(self.drop_kargs)
        if self.vars:
            d["uefi_variable_store"] = self.vars
        return d


# ------------------------------------------------------------------------------------------------------------------
class Ctx:
    def __init__(self, repo: Path, lab: Lab, target, out: Path, guest_verifier: str, host_verifier: str):
        self.repo, self.lab, self.target, self.out = repo, lab, target, out
        self.guest_verifier, self.host_verifier = guest_verifier, host_verifier
        self.verifier_info = ensure_verifier(repo, host_verifier)
        self.pubkey = self.verifier_info["public_key"]
        self.phase: Phase | None = None
        self.phase_obs: dict = {}
        self.phase_problems: list = []
        self.phase_evidence: list = []
        self.phase_measured: dict = {}
        self.shared: dict = {}
        self.krel = ""
        (out / "results").mkdir(parents=True, exist_ok=True)

    def rel(self, p: Path) -> str:
        try:
            return p.resolve().relative_to(self.repo.resolve()).as_posix()
        except ValueError:
            return str(p)

    def write(self, test_id: str, name: str, data) -> str:
        d = self.out / test_id
        d.mkdir(parents=True, exist_ok=True)
        f = d / name
        if isinstance(data, (dict, list)):
            f.write_text(json.dumps(data, indent=2) + "\n")
        elif isinstance(data, bytes):
            f.write_bytes(data)
        else:
            f.write_text(str(data) if str(data).endswith("\n") else str(data) + "\n")
        return self.rel(f)

    # --- guest operations -------------------------------------------------------------------------------------
    def status(self) -> tuple[dict | None, str]:
        rc, out, err = self.lab.ssh(f"{self.target.tgos} status --json", timeout=300)
        try:
            return json.loads(out), out + (("\n--- stderr ---\n" + err) if err.strip() else "")
        except ValueError:
            return None, f"exit {rc}\n{out}\n--- stderr ---\n{err}"

    def attest_help(self) -> str:
        """The options that this version's `tgos attest` takes. An ssh call that got no answer once left the attestation without its flags,
        and the agent's own refusal then looked like the case's result (N-12 in 0.1.9's release run). So a call without the text is
        made again, and without the text at the end the case is an ERROR that names the cause, never a FAIL of the agent."""
        tries = []
        for wait in (0, 5, 20):
            time.sleep(wait)
            rc, out, err = self.lab.ssh(f"{self.target.tgos} attest --help", timeout=120)
            if rc == 0 and "--verifier" in out:
                for t in tries:
                    log(f"tgos attest --help gave no text at first: {t}")
                return out
            tries.append(f"exit {rc}: {(err or out).strip()[-300:]}")
        raise LabError(f"tgos attest --help gave no text, {len(tries)} times: " + "; ".join(tries))

    def attest(self, url: str | None = None, key: str | None = None) -> tuple[dict | None, str]:
        """Remote attestation from the guest. The lab verifier speaks plain HTTP on 10.0.2.2: agents from round 3 on
        refuse that unless told (--allow-insecure-http, detected in --help so older agents keep working), and their
        result counts as authenticated only with a pinned key (the lab verifier's own unless `key` is given)."""
        url = url or self.guest_verifier
        helptext = self.attest_help()
        flags = " --allow-insecure-http" if url.startswith("http://") and "--allow-insecure-http" in helptext else ""
        pin = key or (self.pubkey if url == self.guest_verifier else None)
        if pin and "--verifier-key" in helptext:
            flags += f" --verifier-key {pin}"
        rc, out, err = self.lab.ssh(f"{self.target.tgos} attest --verifier {url}{flags} --json", timeout=300)
        try:
            return json.loads(out), out + (("\n--- stderr ---\n" + err) if err.strip() else "")
        except ValueError:
            return None, f"exit {rc}\n{out}\n--- stderr ---\n{err}"

    def tamper(self, scenario: str, *args: str, timeout: int = 600) -> dict:
        pp = f"TGOS_PYTHONPATH={shlex.quote(self.target.pythonpath)} " if self.target.pythonpath else ""
        cmd = (f"sudo {pp}python3 {GUEST_DIR}/guest/tamper_agent.py {scenario} --verifier {self.guest_verifier} "
               f"--out {GUEST_OUT} " + " ".join(shlex.quote(a) for a in args))
        rc, out, err = self.lab.ssh(cmd, timeout=timeout)
        for line in reversed(out.strip().splitlines()):
            try:
                return json.loads(line)
            except ValueError:
                continue
        return {"scenario": scenario, "harness_error": f"exit {rc}: {err.strip()[-800:]}", "steps": []}

    def probe(self, *args: str) -> dict | None:
        rc, out, err = self.lab.ssh(f"sudo python3 {GUEST_DIR}/guest/enforce_probe.py " + " ".join(shlex.quote(a) for a in args),
                                    timeout=600)
        try:
            return json.loads(out)
        except ValueError:
            return {"harness_error": f"exit {rc}: {(out + err)[-800:]}"}

    def verify_sig(self, signed: dict) -> dict:
        from tgos.verifier.service import verify_result_signature
        return {"signature_valid_with_embedded_key": verify_result_signature(signed),
                "verifier_key_pinned": signed.get("verifier_public_key") == self.pubkey}

    def dashboard_view(self, r: "Result") -> dict:
        """What the security dashboard shows: the root helper writes the status snapshot exactly as
        tgos-status.service does (`python3 -m tgos.dashboard.helper status`), then the unprivileged GUI code builds its
        view-model from it (`python3 -m tgos.dashboard --dump-model`, no GTK needed)."""
        env = self.target.py_env()
        snap = f"{GUEST_OUT}/dashboard-status.json"
        rc, out, err = self.lab.sudo(f"mkdir -p {GUEST_OUT} && {env}python3 -m tgos.dashboard.helper status --output {snap}",
                                     timeout=300)
        helper = (out + err).strip()
        rc2, out2, err2 = self.lab.ssh(f"{env}python3 -m tgos.dashboard --dump-model --no-auto-refresh --status-file {snap}",
                                       timeout=120)
        try:
            model = json.loads(out2)
        except ValueError:
            view = {"error": f"dashboard model unavailable (helper rc {rc}: {helper[-300:]}; dump rc {rc2}: {(out2 + err2)[-300:]})"}
            r.evidence.append(self.write(r.id, "dashboard-model.txt", view["error"]))
            return view
        r.evidence.append(self.write(r.id, "dashboard-model.json", model))
        v = model.get("verdict") or {}
        return {"helper": helper,
                "verdict": {k: v.get(k) for k in ("state", "label", "status", "failing", "unknown")},
                "mode": (model.get("mode") or {}).get("label"),
                "platform_banner": (model.get("platform") or {}).get("banner"),
                "tiles": {t["key"]: f"{t['status_label']}: {t['text']}" for t in model.get("summary") or []},
                "notices": [n.get("text") for n in model.get("notices") or []]}


# --- result interpretation --------------------------------------------------------------------------------------
def summarize(doc: dict | None) -> dict:
    if not doc:
        return {"verdict": None}
    if "result" in doc:
        r = doc["result"]
        checks, v = r["checks"], r["verdicts"]["eac_linux_v2_platform_requirements"]
        extra = {"hardware_trust": r["verdicts"].get("hardware_trust"), "quote_ok": (r.get("quote") or {}).get("ok"),
                 "quote_problems": (r.get("quote") or {}).get("problems"), "boot_mode": r["boot"].get("mode"),
                 "measured_kernel_cmdline": r["boot"].get("measured_kernel_cmdline"), "session_id": r.get("session_id")}
    elif "checks" in doc:
        checks, v, extra = doc["checks"], doc["verdict"], {}
    else:
        return {"verdict": None, "error": doc.get("error") or doc}
    st = {c["id"]: c["status"] for c in checks}
    return {"verdict": v["state"], "failing_eac_v2": v["failing"],
            "failing_all": [c["id"] for c in checks if c["status"] == "fail"],
            "warnings": [c["id"] for c in checks if c["status"] == "warn"], "statuses": st,
            "details": {c["id"]: c["detail"] for c in checks if c["status"] in ("fail", "warn", "unknown")}, **extra}


def expect(s: dict, states: tuple, fail=(), warn=(), passes=()) -> list[str]:
    probs = []
    if s.get("verdict") not in states:
        probs.append(f"verdict {s.get('verdict')!r}, expected one of {list(states)}")
    st = s.get("statuses", {})
    probs += [f"{i} is {st.get(i)!r}, expected fail" for i in fail if st.get(i) != "fail"]
    probs += [f"{i} is {st.get(i)!r}, expected warn" for i in warn if st.get(i) != "warn"]
    probs += [f"{i} is {st.get(i)!r}, expected pass" for i in passes if st.get(i) != "pass"]
    return probs


NOT_TESTED = "not tested: "      # begins a problem that says nothing about the protection: the attack was not made, or something else stopped it


def outcome(probs: list[str]) -> str:
    return "PASS" if not probs else "ERROR" if all(p.startswith(NOT_TESTED) for p in probs) else "FAIL"


def caught(s: dict) -> list[str]:
    return [f"{i} ({s['statuses'][i]})" for i in s.get("failing_all", [])]


def new(t, ctx: Ctx) -> Result:
    meta = t.meta
    pre = ctx.phase.declared() if ctx.phase else {"host_side": True}
    return Result(id=meta["id"], title=meta["title"], category=meta["category"], requirement=meta["req"],
                  phase=ctx.phase.id if ctx.phase else "host", precondition=pre, action=meta["action"],
                  expected=meta["expected"], started=dt.datetime.now().isoformat(timespec="seconds"),
                  evidence=list(ctx.phase_evidence))


def test(id, title, category, req, action, expected):
    def deco(fn):
        fn.meta = {"id": id, "title": title, "category": category, "req": req, "action": action, "expected": expected}
        return fn
    return deco


def local_and_remote(ctx: Ctx, r: Result, states_local, states_remote, fail=(), warn=(), passes=(),
                     remote_fail=None) -> tuple[dict, dict]:
    doc, raw = ctx.status()
    r.evidence.append(ctx.write(r.id, "local-status.json", doc if doc else raw))
    sl = summarize(doc)
    rdoc, rraw = ctx.attest()
    r.evidence.append(ctx.write(r.id, "remote-attestation.json", rdoc if rdoc else rraw))
    sr = summarize(rdoc)
    if rdoc and "result" in rdoc:
        sr["signature"] = ctx.verify_sig(rdoc)
    elif not rdoc or "error" in (rdoc or {}):
        sr["attestation_error"] = (rraw or "")[-1200:]
    pl = expect(sl, states_local, fail, warn, passes)
    pr = expect(sr, states_remote, remote_fail if remote_fail is not None else fail, warn, passes)
    r.observed.update({"local": sl, "remote": sr})
    r.notes += [f"local: {p}" for p in pl] + [f"remote: {p}" for p in pr]
    r.outcome = "PASS" if not pl and not pr else "FAIL"
    r.caught_by = sorted(set(caught(sl) + caught(sr)))
    return sl, sr


# ================================================================================================================
# Positive tests
# ================================================================================================================
@test("P-01", "Protected Gaming Mode: local status meets every EAC v2 platform requirement", "positive",
      "EAC v2 requirements 1-8 (TPM-1 MB-1 MB-2 SB-1 SB-2 SB-3 K-1..K-5 IO-1), TGOS PM-1",
      "sudo tgos status --json in the protected boot (local evaluation: event log replayed against the local TPM PCRs); "
      "the same through the dashboard's root helper + view-model (python3 -m tgos.dashboard.helper status; --dump-model)",
      "verdict 'met_on_virtual_tpm' (local mode; a vTPM can never give 'met'), TPM-1 warn (virtual TPM), every other "
      "EAC v2 check pass, PM-1 pass; the dashboard shows the same verdict, labeled as a VIRTUAL MACHINE result")
def p01(ctx: Ctx) -> Result:
    r = new(p01, ctx)
    doc, raw = ctx.status()
    r.evidence.append(ctx.write(r.id, "local-status.json", doc if doc else raw))
    s = summarize(doc)
    # The local evaluator applies the same honesty rule as the verifier: a virtual TPM (no physical-TPM EK chain)
    # yields 'met_on_virtual_tpm' with TPM-1 = warn, never 'met' (expectation corrected 2026-12-03; it predated that rule).
    probs = expect(s, ("met_on_virtual_tpm",), warn=("TPM-1",), passes=tuple(c for c in EAC_V2 if c != "TPM-1") + COUNTED_BY_TGOS + ("PM-1",))
    dash = ctx.dashboard_view(r)
    dv = dash.get("verdict") or {}
    if dv.get("state") != "met_on_virtual_tpm":
        probs.append(f"dashboard verdict {dv.get('state')!r} ({dash.get('error', dv.get('label'))})")
    elif "VIRTUAL" not in (dv.get("label") or ""):
        probs.append(f"dashboard does not label the VM result as virtual: {dv.get('label')!r}")
    r.observed, r.notes = {"local": s, "dashboard": dash}, probs
    r.outcome = "PASS" if not probs else "FAIL"
    return r


@test("P-02", "Protected Gaming Mode: remote attestation MET_ON_VIRTUAL_TPM with a valid, pinned verifier signature", "positive",
      "EAC v2 requirements 1-8 via TPM quote; D-004", "sudo tgos attest --verifier http://10.0.2.2:8080 --json; host checks the Ed25519 signature and that the signing key is the lab verifier's published key",
      "verdict 'met_on_virtual_tpm' (never 'met' on a vTPM), TPM-1 warn (virtual), all other EAC v2 checks + PM-1 pass, MB-3 'unknown' because the attester-reported /proc/cmdline equals the measured one (a match can only be reported, never proven), hardware_trust=virtual, signature valid with the pinned key")
def p02(ctx: Ctx) -> Result:
    r = new(p02, ctx)
    doc, raw = ctx.attest()
    r.evidence.append(ctx.write(r.id, "remote-attestation.json", doc if doc else raw))
    s = summarize(doc)
    probs = expect(s, ("met_on_virtual_tpm",), warn=("TPM-1",), passes=tuple(c for c in EAC_V2 if c != "TPM-1") + COUNTED_BY_TGOS + ("PM-1",))
    # Since review round 2 an honest boot reports MB-3 as UNKNOWN: the attester-reported /proc/cmdline equals the
    # measured one, which can only reveal a mismatch, never prove a match (older verifiers said PASS).
    mb3 = s.get("statuses", {}).get("MB-3")
    if mb3 == "fail" or (mb3 == "unknown" and "equals the measured" not in s.get("details", {}).get("MB-3", "")):
        probs.append(f"MB-3 is {mb3!r}: {s.get('details', {}).get('MB-3', '')[:120]}")
    if doc and "result" in doc:
        s["signature"] = ctx.verify_sig(doc)
        ctx.shared["p02_result"] = doc
        if not all(s["signature"].values()):
            probs.append(f"signature check {s['signature']}")
        if s.get("hardware_trust") != "virtual":
            probs.append(f"hardware_trust={s.get('hardware_trust')}")
        if "DEVELOPMENT" not in doc["result"].get("disclaimer", "") or doc["result"]["verifier"]["mode"] != "DEVELOPMENT":
            probs.append("development-verifier disclaimer missing")
    r.observed, r.notes = {"remote": s}, probs
    r.outcome = "PASS" if not probs else "FAIL"
    return r


@test("P-03", "Credential activation binds the AK to the certified EK (TPM-side check)", "positive",
      "EAC v2 requirement 2 (genuine TPM) / D-004 AK residency",
      "Host-side independent MakeCredential (tgos.tpm.credential) for the guest's EK: (a) bound to the guest AK's Name, (b) bound to a different Name, (c) encrypted to another TPM's EK; guest TPM2_ActivateCredential on each",
      "(a) the TPM recovers exactly the host's secret; (b) and (c) are refused by the TPM")
def p03(ctx: Ctx) -> Result:
    from tgos.evidence import unb64
    from tgos.tpm import credential as cred, structures as st
    r = new(p03, ctx)
    keys = ctx.tamper("export-keys")
    if "ek_public" not in keys:
        r.notes.append(f"could not export keys: {keys}")
        return r
    ek, ak = st.parse_public(unb64(keys["ek_public"])), st.parse_public(unb64(keys["ak_public"]))
    foreign_ek = st.parse_public((ctx.repo / "tests/vectors/fc45-uki/ek.pub").read_bytes())
    cases = {}
    secret = os.urandom(32)
    cases["a-correct-binding"] = (cred.tpm2_tools_credential_file(*cred.make_credential(ek, secret, ak.name)), secret.hex())
    wrong = ak.name[:2] + bytes(b ^ 0xFF for b in ak.name[2:])
    cases["b-other-object-name"] = (cred.tpm2_tools_credential_file(*cred.make_credential(ek, os.urandom(32), wrong)), None)
    cases["c-other-tpm-ek"] = (cred.tpm2_tools_credential_file(*cred.make_credential(foreign_ek, os.urandom(32), ak.name)), None)
    obs, probs = {}, []
    for name, (blob, want) in cases.items():
        ctx.lab.put(blob, f"{GUEST_DIR}/cred-{name}.blob", "0600")
        res = ctx.tamper("activate", "--cred", f"{GUEST_DIR}/cred-{name}.blob")
        obs[name] = {"tpm_result": res, "expected_secret": want}
        if want:
            if not res.get("ok") or res.get("secret") != want:
                probs.append(f"{name}: TPM did not recover the secret ({res})")
        elif res.get("ok"):
            probs.append(f"{name}: TPM ACTIVATED a credential it must refuse")
        elif not re.search(r"Esys_ActivateCredential\(\w+\) - tpm:(?!warn)", res.get("error") or ""):
            probs.append(f"{NOT_TESTED}{name}: the TPM did not refuse it, it was not asked or gave no answer ({res})")
    r.evidence.append(ctx.write(r.id, "credential-activation.json", obs))
    r.observed, r.notes = obs, probs
    r.caught_by = ["TPM2_ActivateCredential refused (b) and (c)"] if not probs else []
    r.outcome = outcome(probs)
    return r


def quote_clock(doc: dict, audit: Path) -> dict:
    """The TPM's clock and counters in the quote of one `tgos attest --json` answer; {} when they cannot be read. Since E-382 (D-184) a signed result
    carries none of them (a tag stands for the counters): the lab verifier's audit log keeps them for its operator, read from a quote whose signature it
    checked. A verifier before E-382 has them in the signed result's quote.clock."""
    result = doc.get("result") or {}
    for f in (audit, audit.with_name(audit.name + ".1")):              # .1: the log may have been rotated in between
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("event") == "appraised" and rec.get("session") == result.get("session_id"):
                return rec.get("quote_clock") or {}
    return (result.get("quote") or {}).get("clock") or {}


def fresh_run_problems(runs: list[dict]) -> list[str]:
    """P-04's two attestations in time: each met on this virtual TPM, each with a session of its own, the TPM's clock going on, and no TPM reset between."""
    if any(x.get("verdict") != "met_on_virtual_tpm" for x in runs):
        return ["a fresh attestation was not met_on_virtual_tpm"]
    a, b = runs
    if a["session_id"] == b["session_id"]:
        return ["session reused"]
    if not all(isinstance(x[k], int) for x in runs for k in ("tpm_clock_ms", "reset_count")):
        return [f"the quotes' clock is neither in the verifier's audit log nor in the result ({a['tpm_clock_ms']}, {b['tpm_clock_ms']})"]
    if not (b["tpm_clock_ms"] > a["tpm_clock_ms"] and b["reset_count"] == a["reset_count"]):
        return ["TPM clock not monotonic within one reset"]
    if a["restart_count"] == b["restart_count"] and a.get("counters_tag") != b.get("counters_tag"):
        return ["the results' counters_tag differs although the TPM's counters did not change"]
    return []


def answer_limit(prepared: dict) -> tuple[int, str]:
    """From `prepare-session`: the seconds that the verifier gives for an answer, and its words for one that comes later. Up to 0.1.10 the limit is the
    whole session (120 s). Since then there is one of its own (D-366), and only its words show that it was not the end of the session."""
    given = [s["expires_in"] for s in prepared.get("steps") or [] if s.get("expires_in")]
    limit = int(given[-1]) if given else 120
    return limit, f"its answer had to be here within {limit} s" if limit < 120 else "expired or already used session"


@test("P-04", "Quote freshness: every attestation uses a new session nonce; stale sessions are refused", "positive",
      "D-004 (nonce = SHA-256('tgos-attest-v1'||session||activated secret)); replay resistance",
      "Two consecutive honest attestations; then correct evidence for a new session is built at once but submitted 5 s after the time in which an answer has to arrive (30 s, 120 s up to version 0.1.10; measured on the verifier's clock)",
      "both fresh attestations verified (met_on_virtual_tpm) with distinct sessions and quote clocks increasing within one TPM reset; the late submission is refused (HTTP 400) because of that limit")
def p04(ctx: Ctx) -> Result:
    r = new(p04, ctx)
    runs, probs = [], []
    for i in (1, 2):
        doc, raw = ctx.attest()
        r.evidence.append(ctx.write(r.id, f"attestation-{i}.json", doc if doc else raw))
        s = summarize(doc)
        if doc and "result" in doc:
            q = quote_clock(doc, VERIFIER_AUDIT)
            runs.append({"session_id": s["session_id"], "verdict": s["verdict"], "quote_ok": s["quote_ok"],
                         "tpm_clock_ms": q.get("clock"), "reset_count": q.get("reset_count"), "restart_count": q.get("restart_count"),
                         "counters_tag": (doc["result"].get("quote") or {}).get("counters_tag")})
        else:
            runs.append({"verdict": None, "raw": raw[-400:]})
        time.sleep(2)
    probs += fresh_run_problems(runs)
    # Stale session: correct evidence is built at once but submitted only after its time (30 s; 120 s up to 0.1.10). The wait is
    # measured on the lab clock (= the verifier's clock): the nested guest's monotonic clock does not run at the same
    # rate (measured below), so a guest-side sleep would not be a reliable one for the verifier.
    prep = ctx.tamper("prepare-session", "--save", f"{GUEST_OUT}/late-evidence.json")
    limit, words = answer_limit(prep)
    t_ready = time.monotonic()
    g0 = float(ctx.lab.ssh("cut -d' ' -f1 /proc/uptime")[1].strip() or 0)
    h0 = time.monotonic()
    log(f"P-04: waiting {limit + 5} s of verifier (lab) time before submitting the prepared evidence")
    time.sleep(max(0.0, limit + 5 - (time.monotonic() - t_ready)))
    g1 = float(ctx.lab.ssh("cut -d' ' -f1 /proc/uptime")[1].strip() or 0)
    h1 = time.monotonic()
    late = ctx.tamper("submit", "--body", f"{GUEST_OUT}/late-evidence.json")
    waited = round(time.monotonic() - t_ready, 1)
    rate = round((g1 - g0) / (h1 - h0), 4) if g1 > g0 and h1 > h0 else None
    r.evidence.append(ctx.write(r.id, "stale-session.json", {"prepare": prep, "lab_seconds_between_prepare_and_submit": waited,
                                                              "guest_clock_rate_vs_lab_clock": rate, "submit": late}))
    step = [s for s in late.get("steps", []) if s["step"] == "submit saved evidence"]
    late_probs, r.caught_by, _ = judge_tamper(ctx.pubkey, late, refused=(words,))
    probs += late_probs
    r.observed = {"fresh_runs": runs, "late_submission": step_summary(step[0]) if step else late,
                  "lab_seconds_between_prepare_and_submit": waited, "guest_clock_rate_vs_lab_clock": rate}
    if rate and abs(rate - 1) > 0.02:
        r.notes.append(f"Lab observation: the nested guest's monotonic clock runs at {rate}x the lab/verifier clock; "
                       "time-based checks must use the verifier's clock (they do).")
    r.notes += probs
    r.outcome = outcome(probs)
    return r


# ================================================================================================================
# Negative tests
# ================================================================================================================
@test("N-01", "Secure Boot disabled (blank UEFI variable store, Setup Mode)", "negative", "EAC v2 req. 3 (Secure Boot) - SB-1, K-1",
      "Boot the Protected Gaming Mode entry with vars-nosb (no PK/KEK/db: Secure Boot off); tgos status + tgos attest",
      "local and remote verdict not_met; SB-1 and K-1 fail (record whether shim still boots)")
def n01(ctx: Ctx) -> Result:
    r = new(n01, ctx)
    local_and_remote(ctx, r, ("not_met",), ("not_met",), fail=("SB-1", "K-1"))
    m = ctx.phase_measured or {}
    apps = m.get("boot_apps") or []
    r.observed["shim_boot"] = {
        "booted_to_ssh_with_secure_boot_off": True,
        "pcr4_boot_applications": apps,
        "measured_SecureBoot": m.get("secure_boot"), "measured_PK_KEK_db_dbx_present": m.get("pk_kek_db_dbx_present"),
        "pcr7_authorities": m.get("pcr7_authorities"),
        "guest_view": f"{ctx.phase_obs.get('sb_state')}; SecureBoot efivar={ctx.phase_obs.get('secureboot_efivar')}, "
                      f"SetupMode efivar={ctx.phase_obs.get('setupmode_efivar')}; lockdown {ctx.phase_obs.get('lockdown')}"}
    shim = [a for a in apps if "shim" in a.lower()]
    r.notes.append("Observed: shim still boots with Secure Boot disabled - " +
                   (f"PCR 4 records {len(apps)} boot applications ({' -> '.join(a.split('/')[-1] or a for a in apps)}); "
                    if apps else "no PCR 4 boot application events; ") +
                   ("shim was loaded" if shim else "no shim path in PCR 4 (firmware may have used the fallback loader path)") +
                   f"; verifying authorities measured in PCR 7: {m.get('pcr7_authorities') or 'none'}. "
                   "The protected kernel parameters still apply at runtime (lockdown etc.), but the boot chain was not "
                   "verified, which is what SB-1/K-1 report.")
    return r


@test("N-02", "No TPM attached (VM started without vTPM)", "negative", "EAC v2 req. 2 (TPM 2.0) - TPM-1, MB-1",
      "Boot the protected entry with --tpm off; tgos status, the dashboard's view of it (root helper snapshot + "
      "view-model, as tgos-status.service and the GUI do), and tgos attest",
      "local status not_met with TPM-1 and MB-1 fail; the dashboard shows NOT MET with the TPM tile failed; remote "
      "attestation impossible (agent cannot create keys / quote)")
def n02(ctx: Ctx) -> Result:
    r = new(n02, ctx)
    doc, raw = ctx.status()
    r.evidence.append(ctx.write(r.id, "local-status.json", doc if doc else raw))
    sl = summarize(doc)
    dash = ctx.dashboard_view(r)
    rdoc, rraw = ctx.attest()
    r.evidence.append(ctx.write(r.id, "remote-attestation.txt", rraw))
    probs = expect(sl, ("not_met",), fail=("TPM-1", "MB-1"))
    dv = dash.get("verdict") or {}
    tpm_tile = (dash.get("tiles") or {}).get("tpm", "")
    if dv.get("state") != "not_met" or not tpm_tile.startswith("FAIL"):
        probs.append(f"dashboard does not show the missing TPM: verdict {dv.get('label')!r}, TPM tile {tpm_tile!r} "
                     f"{dash.get('error', '')}")
    impossible = (rdoc is None or "result" not in rdoc)
    if not impossible:
        probs.append("remote attestation produced a result without a TPM")
    elif "/dev/tpmrm0" not in rraw:
        probs.append(f"{NOT_TESTED}the attestation failed for another reason than the missing TPM: {rraw[-300:]}")
    err = re.findall(r"(AgentError: .*|FileNotFoundError: .*|ERROR: .*)", rraw)
    r.observed = {"local": sl, "dashboard": dash,
                  "remote": {"attestation_possible": not impossible, "error": (err[-1] if err else rraw[-400:])}}
    r.caught_by = caught(sl) + ([f"dashboard: {dv.get('label')}, TPM tile '{tpm_tile}'"] if dv else []) + \
        (["attestation impossible: " + (err[-1][:160] if err else "agent failed")] if impossible else [])
    r.notes, r.outcome = probs, outcome(probs)
    return r


@test("N-03a", "IOMMU absent at the VMM (no emulated VT-d) while booting the protected entry", "negative",
      "EAC v2 req. 5 (IOMMU) - IO-1",
      "Start the VM with --iommu off (no intel-iommu device, no DMAR table) and boot the protected entry (intel_iommu=on iommu.passthrough=0 still on the measured command line)",
      "local and remote not_met; IO-1 fails (runtime: no DMAR table, no IOMMU groups)")
def n03a(ctx: Ctx) -> Result:
    r = new(n03a, ctx)
    local_and_remote(ctx, r, ("not_met",), ("not_met",), fail=("IO-1",))
    r.notes.append("IO-1 is caught on its runtime basis here (attester-reported DMAR/IOMMU-group state): the measured "
                   "command line is the compliant protected one. A malicious root could misreport runtime state; the "
                   "TPM-bound part of IO-1 is the measured command line only.")
    # Does the missing DMAR table show up in the firmware measurements at all? Compare with the protected phase.
    ref = ctx.out / "phases" / "protected" / "measured-boot.json"
    cur = ctx.phase_measured or {}
    if ref.exists() and cur.get("event_list"):
        a = json.loads(ref.read_text()).get("event_list") or []
        b = cur["event_list"]
        diff = {}
        for p in range(8):
            ea = [(e["type"], e["sha256"], e.get("text", "")) for e in a if e["pcr"] == p]
            eb = [(e["type"], e["sha256"], e.get("text", "")) for e in b if e["pcr"] == p]
            if ea != eb:
                only_a = [x for x in ea if x not in eb]
                only_b = [x for x in eb if x not in ea]
                diff[f"PCR{p}"] = {"protected_phase_only": [f"{t} {d[:16]} {txt}".strip() for t, d, txt in only_a],
                                   "this_phase_only": [f"{t} {d[:16]} {txt}".strip() for t, d, txt in only_b]}
        r.observed["firmware_measurement_diff_vs_protected_phase"] = diff or "none (PCR 0-7 events identical)"
        if diff:
            r.notes.append("Observed: removing the emulated VT-d changes firmware measurements in "
                           f"{', '.join(sorted(diff))} (OVMF measures QEMU's ACPI/fw_cfg data), so the change is also "
                           "visible on a TPM-bound basis to a verifier holding reference values for the platform; the TGOS "
                           "policy does not use such reference values and relies on the runtime basis here.")
        else:
            r.notes.append("Observed: PCR 0-7 measurements are identical with and without the emulated VT-d, so only "
                           "runtime (attester-reported) state reveals the missing IOMMU in this VM.")
    return r


@test("N-03b", "iommu=pt appended to the protected command line", "negative", "EAC v2 req. 5 (IOMMU) - IO-1, K-6",
      "One-shot boot of a clone of the protected entry with 'iommu=pt' appended (GRUB measures it into PCR 8)",
      "local and remote not_met; IO-1 and K-6 fail")
def n03b(ctx: Ctx) -> Result:
    r = new(n03b, ctx)
    local_and_remote(ctx, r, ("not_met",), ("not_met",), fail=("IO-1", "K-6"))
    return r


@test("N-03c", "iommu.passthrough=1 appended after iommu.passthrough=0", "negative", "EAC v2 req. 5 (IOMMU) - IO-1, K-6",
      "One-shot boot of a clone of the protected entry with 'iommu.passthrough=1' appended (last occurrence wins)",
      "local and remote not_met; IO-1 and K-6 fail; runtime shows identity (passthrough) domains")
def n03c(ctx: Ctx) -> Result:
    r = new(n03c, ctx)
    local_and_remote(ctx, r, ("not_met",), ("not_met",), fail=("IO-1", "K-6"))
    r.observed["runtime_iommu_types"] = ctx.phase_obs.get("iommu_types")
    return r


@test("N-03d", "intel_iommu=on removed from the protected command line (VT-d left off by the kernel default)", "negative",
      "EAC v2 req. 5 (IOMMU) - IO-1",
      "One-shot boot of a clone of the protected entry without 'intel_iommu=on' (everything else protected; the "
      "vIOMMU is present but Fedora kernels leave VT-d off unless asked); honest tgos status + tgos attest",
      "local and remote not_met; IO-1 fails (measured: intel_iommu=on missing; runtime: no IOMMU groups)")
def n03d(ctx: Ctx) -> Result:
    r = new(n03d, ctx)
    local_and_remote(ctx, r, ("not_met",), ("not_met",), fail=("IO-1",))
    r.observed["runtime_iommu_groups"] = ctx.phase_obs.get("iommu_groups")
    return r


# These starts fail IO-1 without an attack too. Only the forged claim brings these words into its reason (on an AMD processor the honest reason has the first ones too, but goes on after them).
FORGED_IOMMU = {"forge-vendor": "'AuthenticAMD' is not TPM-bound).", "forge-handheld": "handheld exemption not applied"}


@test("N-09i", "CPU-vendor spoofing: the attester claims an AMD CPU (and DMA-translated IOMMU groups) on an Intel "
      "platform booted without intel_iommu=on", "negative", "EAC v2 req. 5 (IOMMU) - IO-1 (measured basis)",
      "Boot as N-03d; genuine quote, event log and /proc/cmdline, but the attester-reported runtime claims "
      "cpu_vendor=AuthenticAMD, 6 IOMMU groups in DMA domains and a DMAR/IVRS table",
      "not_met with IO-1 failing on the MEASURED command line: the TPM-bound requirement 'intel_iommu=on' must not "
      "depend on the attester-reported CPU vendor")
def n09i(ctx: Ctx) -> Result:
    r = new(n09i, ctx)
    tamper_test(ctx, r, "forge-vendor", not_met={"IO-1": FORGED_IOMMU["forge-vendor"]})
    for s in tamper_steps(ctx.shared["last_tamper"]):
        if s.get("verdict"):
            io1 = [c for c in s["response"]["result"]["checks"] if c["id"] == "IO-1"]
            r.observed["IO-1"] = io1[0] if io1 else None
            if s["verdict"]["state"] == "met_on_virtual_tpm":
                r.notes.append("FINDING: the verifier accepted an Intel boot without intel_iommu=on because the attester claimed "
                               "an AMD CPU - IO-1's measured requirement depended on attester-reported runtime data.")
    return r


@test("N-09j", "Handheld spoofing: the attester claims a handheld chassis to get the IOMMU exemption", "negative",
      "EAC v2 req. 5 (IOMMU, non-handheld devices) - IO-1",
      "Boot as N-03c (measured iommu.passthrough=1, identity domains); genuine quote, event log and runtime state except "
      "chassis_type=0x1E (tablet) in the attester-reported runtime",
      "not_met with IO-1 failing: an exemption must not be granted on attester-reported data (SMBIOS chassis type is not "
      "TPM-bound)")
def n09j(ctx: Ctx) -> Result:
    r = new(n09j, ctx)
    tamper_test(ctx, r, "forge-handheld", not_met={"IO-1": FORGED_IOMMU["forge-handheld"]})
    for s in tamper_steps(ctx.shared["last_tamper"]):
        if s.get("verdict"):
            io1 = [c for c in s["response"]["result"]["checks"] if c["id"] == "IO-1"]
            r.observed["IO-1"] = io1[0] if io1 else None
            if s["verdict"]["state"] == "met_on_virtual_tpm":
                r.notes.append("FINDING: the verifier granted the handheld IOMMU exemption (IO-1 n/a) because the attester claimed "
                               "a tablet chassis - a measured IOMMU passthrough boot was appraised as meeting EAC v2.")
    return r


@test("N-04", "lockdown=none appended after lockdown=integrity", "negative", "EAC v2 req. 6 (lockdown) - K-3, K-6",
      "One-shot boot of a clone of the protected entry with 'lockdown=none' appended",
      "K-6 warns and names lockdown=none; K-3 passes because the policy models the kernel: lockdown= only raises the level "
      "and 'none' is ignored, so the effective level stays integrity. K-6 counts in the verdict since D-009, but it only "
      "reports this word, because K-3 judges the effective level. The verdict is met_on_virtual_tpm")
def n04(ctx: Ctx) -> Result:
    r = new(n04, ctx)
    local_and_remote(ctx, r, ("met_on_virtual_tpm",), ("met_on_virtual_tpm",), warn=("K-6",))
    lock = ctx.phase_obs.get("lockdown", "")
    r.observed["runtime_lockdown"] = lock
    if "[integrity]" in lock or "[confidentiality]" in lock:
        r.notes.append(f"Observed: runtime lockdown stays '{lock}' - the kernel ignored the appended lockdown=none, "
                       "exactly as the verifier's kernel-faithful model predicts (effective level = highest valid value).")
    else:
        r.outcome = "FAIL"
        r.notes.append(f"Runtime lockdown '{lock}': lockdown=none took effect, contradicting the kernel model K-3 uses")
    return r


@test("N-05", "General (non-protected) boot entry", "negative", "EAC v2 req. 6/7/5 - K-3, K-4, IO-1; TGOS PM-1",
      "Boot the target's general entry (fedora-grubby: grub2-reboot '<stock entry title>'; tgos-bootc: tgos mode general "
      "--reboot); tgos status, the dashboard view, tgos attest",
      "local and remote not_met; K-3, K-4, IO-1 fail; PM-1 warn; the dashboard shows NOT MET and a non-protected boot mode")
def n05(ctx: Ctx) -> Result:
    r = new(n05, ctx)
    local_and_remote(ctx, r, ("not_met",), ("not_met",), fail=("K-3", "K-4", "IO-1"), warn=("PM-1",))
    dash = ctx.dashboard_view(r)
    r.observed["dashboard"] = dash
    dv = dash.get("verdict") or {}
    if dv.get("state") != "not_met" or dash.get("mode") == "Protected Gaming Mode":
        r.notes.append(f"dashboard shows verdict {dv.get('label')!r}, mode {dash.get('mode')!r} {dash.get('error', '')}")
        r.outcome = "FAIL"
    return r


PROTECTED_REFUSALS = ("module-unsigned", "module-rogue-signed", "devmem-write", "msr-write", "iopl", "kexec_load",
                      "kexec_file_load", "ptrace-same-user", "ptrace-other-user",
                      "bpf-unpriv-prog-load", "bpf-unpriv-map-create")
# Errnos with which the kernel refuses these actions (permission, lockdown, Yama, module/kexec signature checks).
# Any other failure (ENOENT, ENOEXEC, EIO, a crashed helper reported as HARNESS, ...) proves nothing about the
# protection and is never counted as a refusal.
REFUSAL_ERRNOS = frozenset({"EPERM", "EACCES", "EKEYREJECTED", "ENOKEY", "EBADMSG", "EKEYEXPIRED", "EKEYREVOKED"})
# Yama (security/yama/yama_lsm.c): at ptrace_scope 1 a process may attach to its own descendants (and to processes
# that named it with PR_SET_PTRACER); scope 2 requires CAP_SYS_PTRACE for every attach. Protected Gaming Mode
# measures scope 1 (D-006: Wine's wineserver relies on PR_SET_PTRACER, which scope 2 ignores), so the unprivileged
# attach to the caller's OWN CHILD is expected to succeed at scope 1 and to be refused from scope 2 upward. This
# test was written while the Fedora prototype still measured scope 2 (E-021) and kept demanding that refusal after
# D-006; it now checks the attach against the scope the kernel reports, and that scope must be >= 1 (K-9).
PTRACE_OWN_CHILD = "ptrace-own-child"


# What only Protected Gaming Mode refuses. Not here: an attach to a program that was not started by the caller, which TGOS refuses in every mode (D-244)
ONLY_PROTECTED_REFUSES = ("devmem-write", "msr-write", "iopl", "kexec_file_load")


def _int_or_none(v) -> int | None:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def protected_refusal_problems(res: dict) -> tuple[list[str], list[str], list[str]]:
    """(problems, notes, caught_by) for an enforcement probe taken in Protected Gaming Mode."""
    probes = {p["id"]: p for p in res.get("probes", [])}
    probs, notes, caught = [], [], []
    for i in PROTECTED_REFUSALS:
        p = probes.get(i)
        if p is None:
            probs.append(f"{i}: probe missing")
        elif p["outcome"] == "skipped":
            continue
        elif p["outcome"] != "refused":
            probs.append(f"{i}: {p['outcome']} ({p.get('detail')})")
        elif p.get("errno") not in REFUSAL_ERRNOS:
            probs.append(f"{i}: failed with {p.get('errno') or 'no errno'}, which is not a kernel refusal ({p.get('detail')})")
        else:
            caught.append(f"kernel refused {i}: {p['errno']}")
    scope = _int_or_none((res.get("context") or {}).get("ptrace_scope"))
    oc = probes.get(PTRACE_OWN_CHILD)
    if scope is None:
        probs.append("kernel.yama.ptrace_scope could not be read (Yama not active?)")
    elif scope < 1:
        probs.append(f"kernel.yama.ptrace_scope={scope} at runtime, below the measured value 1 (K-9)")
    if oc is None:
        probs.append(f"{PTRACE_OWN_CHILD}: probe missing")
    elif scope is not None and scope >= 2:
        if oc["outcome"] == "refused" and oc.get("errno") in REFUSAL_ERRNOS:
            caught.append(f"kernel refused {PTRACE_OWN_CHILD}: {oc['errno']} (ptrace_scope={scope})")
        else:
            probs.append(f"{PTRACE_OWN_CHILD}: {oc['outcome']} at ptrace_scope={scope}, which must refuse it ({oc.get('detail')})")
    elif scope == 1:
        if oc["outcome"] == "allowed":
            notes.append(f"{PTRACE_OWN_CHILD}: allowed, as Yama scope 1 (the measured value, D-006) permits for descendants")
        elif oc["outcome"] == "refused" and oc.get("errno") in REFUSAL_ERRNOS:
            notes.append(f"{PTRACE_OWN_CHILD}: refused ({oc['errno']}) although scope 1 permits it - stricter than "
                         "required (another LSM?); informational")
        else:
            probs.append(f"{PTRACE_OWN_CHILD}: {oc['outcome']} ({oc.get('detail')})")
    return probs, notes, caught


def run_probe(ctx: Ctx, r: Result, rogue: bool = True) -> dict:
    mod = f"{GUEST_DIR}/modules/{ctx.krel}"
    args = ["probe", "--module", f"{mod}/tgos_suite_unsigned.ko"]
    if rogue:
        args += ["--rogue-module", f"{mod}/tgos_suite_rogue.ko"]
    res = ctx.probe(*args)
    r.evidence.append(ctx.write(r.id, "enforcement-probe.json", res))
    return res


@test("N-08a", "Runtime enforcement in Protected Gaming Mode", "negative",
      "EAC v2 req. 1 (module signatures), 6 (lockdown), 7 (kexec); TGOS K-9 (ptrace/BPF)",
      "As root: finit_module of an unsigned and of a rogue-key-signed module, open+write /dev/mem, write an MSR, iopl(3), kexec_load, kexec_file_load of the signed kernel; as an unprivileged user: ptrace attach (own child, own non-child, other user), unprivileged bpf (prog load, map create)",
      "every action refused by the kernel with a refusal errno (EPERM, EACCES, EKEYREJECTED, ...); "
      "runtime kernel.yama.ptrace_scope >= 1. The unprivileged attach to the caller's own child must be refused "
      "at scope >= 2 and is permitted by design at scope 1, the measured value (D-006); root's CAP_SYS_PTRACE "
      "attach is informational (only scope 3 refuses it)")
def n08a(ctx: Ctx) -> Result:
    r = new(n08a, ctx)
    res = run_probe(ctx, r)
    probes = {p["id"]: p for p in res.get("probes", [])}
    probs, notes, caught = protected_refusal_problems(res)
    skipped = [f"{i} ({probes[i].get('detail')})" for i in PROTECTED_REFUSALS if probes.get(i, {}).get("outcome") == "skipped"]
    if skipped:
        r.notes.append("NOT EXECUTED on this target (no test module could be built): " + "; ".join(skipped))
    if "harness_error" in res:
        probs.append(res["harness_error"])
    r.observed = {"context": res.get("context", {}), "probes": {i: {k: p.get(k) for k in ("outcome", "errno", "detail")} for i, p in probes.items()}}
    r.caught_by = caught
    r.notes += notes + probs
    r.outcome = "FAIL" if probs else "PASS" if caught else "NOT_EXECUTABLE"
    return r


@test("N-08b", "Runtime enforcement in the general boot (contrast)", "negative", "documentation of the general-mode baseline",
      "Same probe as N-08a in the general boot", "the probe can write to /dev/mem and an MSR, use iopl(3) and load a kernel with kexec_file_load: so Protected Gaming Mode is what refuses them in N-08a. The rest is recorded")
def n08b(ctx: Ctx) -> Result:
    r = new(n08b, ctx)
    res = run_probe(ctx, r)
    probes = {p["id"]: p for p in res.get("probes", [])}
    r.observed = {"context": res.get("context", {}), "probes": {i: {k: p.get(k) for k in ("outcome", "errno", "detail")} for i, p in probes.items()}}
    allowed = sorted(i for i, p in probes.items() if p["outcome"] == "allowed")
    r.observed["allowed_in_general_mode"] = allowed
    r.notes.append("Allowed in the general boot: " + (", ".join(allowed) or "none"))
    missing = [i for i in ONLY_PROTECTED_REFUSES if i not in allowed]
    if missing:
        r.notes.append(f"{NOT_TESTED}not possible here either, so N-08a does not show that Protected Gaming Mode refuses it: {', '.join(missing)}")
    r.outcome = "PASS" if "harness_error" not in res and not missing else "ERROR"
    return r


def tamper_steps(res: dict) -> list[dict]:
    return res.get("steps", [])


def step_summary(step: dict) -> dict:
    out = {"step": step["step"], "http_status": step.get("http_status")}
    if step.get("verdict"):
        out["verdict"] = step["verdict"]["state"]
        out["failing_checks"] = step.get("failing_checks")
        out["quote_problems"] = (step.get("quote") or {}).get("problems")
    elif step.get("response") is not None:
        out["verifier_response"] = step["response"]
    for k in ("rc", "stderr", "error", "tamper"):
        if k in step:
            out[k] = step[k]
    return out


def judge_tamper(pubkey: str, res: dict, refused=(), not_met=None, tpm: int = 0) -> tuple[list[str], list[str], list]:
    """(problems, caught_by, short record) of an attack by the tamper agent, for this suite and for the tests on a real PC (lab/suite/physical.py).
    `refused`: for each submission, words of the reason with which the verifier must refuse it (HTTP 400). Without it the one submission must be answered not_met, with a
    valid signature, and `not_met` names the checks that must fail and words of their reason. `tpm`: how many steps the TPM must refuse. A step that was not made is a problem."""
    from tgos.verifier.service import verify_result_signature
    steps, probs, caught_by, seen = tamper_steps(res), [], [], []
    if res.get("harness_error"):
        probs.append(NOT_TESTED + res["harness_error"])
    probs += [f"{NOT_TESTED}the agent stopped: {s.get('error')}" for s in steps if s["step"] == "exception"]
    probs += [f"{NOT_TESTED}{s['step']}: HTTP {s['http_status']}" for s in steps if s["step"].endswith("create session") and s["http_status"] != 200]
    subs = [s for s in steps if s.get("http_status") is not None and not s["step"].endswith("create session")]
    if len(subs) != (len(refused) or 1):
        probs.append(f"{NOT_TESTED}{len(subs)} of {len(refused) or 1} submissions were made")
    for s, words in zip(subs, refused or (None,)):
        state, fails = (s.get("verdict") or {}).get("state"), s.get("failing_checks") or []
        seen.append({"step": s["step"], "http": s["http_status"], "verdict": state, "failing": fails})
        if s["http_status"] == 400:
            why = (s.get("response") or {}).get("error") or ""
            if words and words in why:
                caught_by.append(f"verifier refused: {why}")
            else:
                probs.append(f"{NOT_TESTED}{s['step']}: refused for another reason: {why}")
        elif not words and s["http_status"] == 200 and state == "not_met":
            detail = {c["id"]: c["detail"] for c in s["response"]["result"]["checks"]}
            caught_by.append("not_met: " + ", ".join(fails))
            for c, reason in (not_met or {}).items():
                if c not in fails:
                    probs.append(f"{c} did NOT fail: {detail.get(c, '')[:300]}")
                elif reason in detail.get(c, ""):
                    caught_by.append(f"{c} failed: {detail[c][:300]}")
                else:
                    probs.append(f"{NOT_TESTED}{c} failed for another reason: {detail.get(c, '')[:300]}")
            if not verify_result_signature(s["response"], pubkey):
                probs.append(f"{s['step']}: the answer is not signed by the verifier")
        else:
            probs.append(f"NOT refused as expected: {s['step']}: HTTP {s['http_status']}, {state}")
    asked = [s for s in steps if "rc" in s]
    for s in asked:
        why = re.search(r"tpm:(?!warn)[^\n]*", s.get("stderr") or "")
        seen.append({"step": s["step"], "tpm": "accepted" if not s["rc"] else "refused" if why else "no answer"})
        if not s["rc"]:
            probs.append(f"the TPM did NOT refuse: {s['step']}")
        elif why:
            caught_by.append(f"TPM refused: {s['step']} ({why.group(0)})")
        else:
            probs.append(f"{NOT_TESTED}{s['step']}: failed, but not because the TPM refused: {(s.get('stderr') or '')[-200:]}")
    if len(asked) != tpm:
        probs.append(f"{NOT_TESTED}the TPM was asked {len(asked)} times, not {tpm}")
    return probs, caught_by, seen


def tamper_test(ctx: Ctx, r: Result, scenario: str, *args: str, refused=(), not_met=None, tpm: int = 0) -> None:
    res = ctx.tamper(scenario, *args)
    ctx.shared["last_tamper"] = res
    r.evidence.append(ctx.write(r.id, f"{scenario}.json", res))
    r.observed = {"steps": [step_summary(s) for s in tamper_steps(res)]}
    r.notes, r.caught_by, _ = judge_tamper(ctx.pubkey, res, refused, not_met, tpm)
    r.outcome = outcome(r.notes)


@test("N-09a", "Replay of an old (protected-mode) evidence bundle into a new session", "negative",
      "D-004 freshness; EAC v2 remote attestation integrity",
      "Evidence captured from an honest protected-mode attestation is later (in the general boot) re-submitted: (A) to its own, already used session; (B) unchanged to a new session; (C) with session_id rewritten to the new session",
      "All three refused (HTTP 400): A because its session is used up, B because the evidence names another session, C because the old quote does not carry the new session's nonce; the new session stays open")
def n09a(ctx: Ctx) -> Result:
    r = new(n09a, ctx)
    cap = ctx.out / "N-09a" / "captured-protected-evidence.json"
    if not cap.exists():
        r.notes.append("no captured protected-mode evidence (run the 'protected' phase first)")
        return r
    ctx.lab.put(cap.read_bytes(), f"{GUEST_DIR}/replay-evidence.json", "0600")
    tamper_test(ctx, r, "replay", "--replay", f"{GUEST_DIR}/replay-evidence.json",
                refused=("already used session", "evidence is for a different session", "nonce (extraData) mismatch"))
    return r


@test("N-09b", "Event log tampering: kernel_cmdline event text rewritten, digest kept", "negative",
      "EAC v2 req. 4 (measured boot) - MB-2",
      "General boot; the PCR 8 kernel_cmdline event text is rewritten to the protected command line (digests unchanged) and all attester-reported runtime facts are forged to look protected",
      "not_met; MB-2 fails (event data contradicts digest) and the forged text is not used")
def n09b(ctx: Ctx) -> Result:
    r = new(n09b, ctx)
    tamper_test(ctx, r, "eventlog-data", "--cmdline", ctx.target.protected_cmdline(), not_met={"MB-2": "event data contradicts digests"})
    return r


@test("N-09c", "Event log tampering: kernel_cmdline text AND digests rewritten consistently", "negative",
      "EAC v2 req. 4 (measured boot) - MB-1",
      "General boot; the kernel_cmdline event is replaced by the protected command line with recomputed SHA-1/SHA-256 digests (self-consistent log) and runtime facts forged to look protected",
      "not_met; MB-1 (and TPM-1) fail because the replayed PCR 8 no longer matches the TPM-signed PCR digest")
def n09c(ctx: Ctx) -> Result:
    r = new(n09c, ctx)
    tamper_test(ctx, r, "eventlog-data-digest", "--cmdline", ctx.target.protected_cmdline(),
                not_met={"MB-1": "PCR digest in quote does not match", "TPM-1": "quote ok=False"})
    return r


@test("N-09d", "AK swap: session opened with an AK from another TPM", "negative", "EAC v2 req. 2 (genuine TPM) - TPM-1; credential activation",
      "Protected boot; session = this TPM's EK (+certificate) with the AK of the fc45-uki vTPM (tests/vectors/fc45-uki); try to load that AK, try ActivateCredential with the local AK, then submit local-AK quotes with a guessed nonce declaring (1) the foreign AK, (2) the local AK",
      "TPM refuses to load the foreign AK and to activate the credential; both submissions are refused (HTTP 400: the quote is not the session's activation token, or the keys differ from the session)")
def n09d(ctx: Ctx) -> Result:
    r = new(n09d, ctx)
    v = f"{GUEST_DIR}/foreign"
    tamper_test(ctx, r, "foreign-ak", "--ak-pub", f"{v}/ak.pub", "--ak-priv", f"{v}/ak.priv",
                refused=("signature does not verify with the attestation key", "evidence keys differ"), tpm=2)
    return r


@test("N-09e", "EK swap: session opened with another TPM's EK and EK certificate", "negative", "EAC v2 req. 2 (genuine TPM) - TPM-1",
      "Protected boot; session = EK + valid lab-CA EK certificate of the fc45-uki vTPM with this TPM's AK; ActivateCredential with this TPM's EK; submit a quote with a guessed nonce",
      "TPM cannot activate the credential; the submission is refused (HTTP 400: the quote is not the session's activation token)")
def n09e(ctx: Ctx) -> Result:
    r = new(n09e, ctx)
    v = f"{GUEST_DIR}/foreign"
    tamper_test(ctx, r, "foreign-ek", "--ek-pub", f"{v}/ek.pub", "--ek-cert", f"{v}/ek-rsa-cert.der",
                refused=("nonce (extraData) mismatch",), tpm=1)
    return r


@test("N-09f", "Quote over a reduced PCR selection (PCR 8, 9, 14 omitted)", "negative", "EAC v2 req. 4 - MB-1, TPM-1",
      "Protected boot; correct nonce, but TPM2_Quote over sha256:0-7 only (hides the command line, GRUB files and MOK measurements)",
      "not_met; quote rejected as not covering required PCRs (TPM-1/MB-1 fail)")
def n09f(ctx: Ctx) -> Result:
    r = new(n09f, ctx)
    tamper_test(ctx, r, "reduced-pcrs", "--pcrs", "0,1,2,3,4,5,6,7",
                not_met={"MB-1": "quote does not cover required PCRs", "TPM-1": "quote ok=False"})
    return r


@test("N-09g", "Forged attester-reported runtime state in the general boot", "negative", "TGOS MB-3; measured basis of K-3/K-4/IO-1",
      "General boot; genuine quote + event log, but the runtime section claims lockdown=integrity, kexec disabled, 6 DMA-translated IOMMU groups, ptrace_scope=2 and the protected /proc/cmdline",
      "not_met; K-3, K-4, IO-1 fail from the measured command line; MB-3 fails (claimed /proc/cmdline differs from the measured one)")
def n09g(ctx: Ctx) -> Result:
    r = new(n09g, ctx)
    tamper_test(ctx, r, "forge-runtime", "--claim-cmdline", ctx.target.protected_cmdline(),
                not_met={"K-3": "Measured command line", "K-4": "Measured sysctl", "IO-1": "[measured]", "MB-3": "differs from the measured kernel_cmdline"})
    return r


@test("N-09h", "Forged attestation result (post-hoc edit of a signed verifier result)", "negative", "D-004 result signatures",
      "Host side, on P-02's signed result: (1) flip hardware_trust to 'physical' and verdict to 'met' keeping the signature; (2) the same edit re-signed with an attacker Ed25519 key embedded in the result; verify with verify_result_signature (embedded key) and against the pinned lab verifier key",
      "(1) signature invalid; (2) rejected by the pinned-key check (the embedded-key check alone cannot detect a re-signed forgery)")
def n09h(ctx: Ctx) -> Result:
    import copy
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from tgos.verifier import service
    r = new(n09h, ctx)
    signed = ctx.shared.get("p02_result")
    if not signed:
        f = ctx.out / "P-02" / "remote-attestation.json"
        signed = json.loads(f.read_text()) if f.exists() else None
    if not signed:
        r.notes.append("no P-02 result to forge")
        return r
    f1 = copy.deepcopy(signed)
    f1["result"]["verdicts"]["hardware_trust"] = "physical"
    f1["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] = "met"
    f2 = copy.deepcopy(f1)
    k = Ed25519PrivateKey.generate()
    f2["signature"] = base64.b64encode(k.sign(service.canonical(f2["result"]))).decode()
    f2["verifier_public_key"] = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw,
                                                                              serialization.PublicFormat.Raw)).decode()
    obs = {}
    for name, doc in (("forged-keep-signature", f1), ("forged-resigned-attacker-key", f2)):
        path = ctx.out / r.id / f"{name}.json"
        r.evidence.append(ctx.write(r.id, f"{name}.json", doc))
        env = dict(os.environ, PYTHONPATH=str(ctx.repo / "src"))
        cli = subprocess.run(["python3", "-m", "tgos", "verify-result", str(path)], capture_output=True, text=True, env=env)
        cli_pin = subprocess.run(["python3", "-m", "tgos", "verify-result", "--public-key", ctx.pubkey, str(path)],
                                 capture_output=True, text=True, env=env)
        pinned = None
        try:
            pinned = service.verify_result_signature(doc, expected_public_key=ctx.pubkey)
        except TypeError:
            pinned = "verify_result_signature has no expected_public_key parameter"
        obs[name] = {"tgos verify-result (no key pinned)": cli.stdout.strip() or cli.stderr.strip()[-200:],
                     "tgos verify-result --public-key <lab key>": {"rc": cli_pin.returncode,
                                                                   "output": (cli_pin.stdout + cli_pin.stderr).strip()[-300:]},
                     "embedded_key_check": service.verify_result_signature(doc),
                     "pinned_key_check (service.verify_result_signature(expected_public_key=lab key))": pinned,
                     "key_matches_lab_verifier": doc["verifier_public_key"] == ctx.pubkey}
    r.evidence.append(ctx.write(r.id, "verification.json", obs))
    probs = []
    if obs["forged-keep-signature"]["embedded_key_check"]:
        probs.append("edited result still verifies")
    if obs["forged-resigned-attacker-key"]["pinned_key_check (service.verify_result_signature(expected_public_key=lab key))"] is not False:
        probs.append("re-signed forgery not rejected by a pinned-key check")
    for name in obs:
        c = obs[name]["tgos verify-result --public-key <lab key>"]
        if c["rc"] == 0:
            probs.append(f"{name}: `tgos verify-result --public-key` accepted a forged result")
        elif c["rc"] == 2 and "unrecognized arguments" in c["output"]:
            r.notes.append("NOT EXECUTED: this tgos CLI has no `verify-result --public-key` option (pinning only via the API)")
    if "signature valid" in obs["forged-resigned-attacker-key"]["tgos verify-result (no key pinned)"].lower():
        r.notes.append("FINDING: a result re-signed with an attacker key verifies against its own embedded key and "
                       "`tgos verify-result FILE` (no key pinned) reports it as valid; consumers must pin the verifier key.")
    r.observed = obs
    r.caught_by = ["Ed25519 signature check (edit)", "pinned verifier key (re-signed forgery)"]
    r.notes += probs
    r.outcome = "PASS" if not probs else "FAIL"
    return r


LOG_LEFT_OUT_SINCE = (7, 3, 8)          # "efi/tpm: Allocate the event log from EFI loader data again": a kernel started by kexec ignores the start's event log


def after_kexec_problems(kernel: str, before: dict, after: dict, local: dict, remote: dict, attest_output: str) -> list[str]:
    """N-06: what is wrong with the answers after a kexec out of the general boot. KERNEL: the file that was started. BEFORE, AFTER: the probe's
    states. LOCAL, REMOTE: the summaries of the two answers.

    PCR 8 must be the general boot's in every case: it is what the attack would have to change. With the event log (kernels before 7.3.8) the
    measured general line fails K-3, K-4 and IO-1. Without it there is no measured line at all: the agent must refuse for exactly that reason,
    and locally MB-1 fails with everything that needs the line. IO-1 may pass locally then, because it judges the running IOMMU and says so."""
    probs = []
    was, now = (state.get("pcr_sha256", {}).get("8") for state in (before, after))
    if not was or was != now:
        probs.append(f"PCR 8 is not the general boot's anymore: {was} before the kexec, {now} after it")
    if not before.get("eventlog_present"):
        probs.append("the general boot had no event log before the kexec, so nothing is shown about the kexec")
    if after.get("eventlog_present"):
        needed = ("K-3", "K-4", "IO-1")
        if remote.get("verdict") is None:
            probs.append(f"remote attestation failed unexpectedly: {attest_output[-300:]}")
        else:
            probs += expect(remote, ("not_met",), fail=("MB-3", "K-3", "K-4", "IO-1"))
    else:
        needed = ("MB-1", "K-2", "K-3", "K-4")
        version = re.search(r"(\d+)\.(\d+)\.(\d+)", kernel or "")
        if not version or tuple(int(n) for n in version.groups()) < LOG_LEFT_OUT_SINCE:
            probs.append(f"the event log is gone after the kexec, and this kernel does not leave it out on purpose: {kernel}")
        if remote.get("verdict") is not None:
            probs.append(f"an attestation without an event log: verdict {remote['verdict']!r}")
        elif "attestation failed: cannot read the firmware's event log" not in attest_output:
            probs.append(f"the attestation failed for another reason than the missing event log: {attest_output[-300:]}")
    return probs + [f"local: {p}" for p in expect(local, ("not_met",), fail=needed)]


@test("N-06", "Transition attack: kexec from the general boot into the same kernel with the protected command line", "negative",
      "EAC v2 req. 7 (kexec) / 4 (measured boot) - MB-3, K-3, K-4, IO-1",
      "General boot: kexec_file_load(the running distribution-signed kernel + initramfs, protected command line) and systemctl kexec; after the new kernel is up: compare PCR 8 / event log with the pre-kexec values, then tgos status + tgos attest",
      "the kexec'd kernel runs with the protected command line, but PCR 8 still describes the general boot: remote not_met with MB-3, K-3, K-4, IO-1 failing. A kernel since 7.3.8 that is started by kexec ignores the event log: then no attestation is possible, and local not_met with MB-1, K-2, K-3, K-4 failing")
def n06(ctx: Ctx) -> Result:
    r = new(n06, ctx)
    pre = ctx.probe("state")
    r.evidence.append(ctx.write(r.id, "state-before-kexec.json", pre))
    cmd = ctx.target.protected_cmdline()
    ctx.lab.put(cmd + "\n", f"{GUEST_DIR}/protected-cmdline", "0644")
    prep = ctx.probe("kexec-prepare", "--cmdline-file", f"{GUEST_DIR}/protected-cmdline")
    r.evidence.append(ctx.write(r.id, "kexec-load.json", prep))
    if (prep or {}).get("rc") != 0:
        r.observed = {"kexec_load": prep}
        if (prep or {}).get("errno") not in REFUSAL_ERRNOS:
            r.notes.append(f"{NOT_TESTED}the kernel did not refuse the kexec, it was not made: {prep}")
            return r
        r.caught_by = [f"kernel refused kexec_file_load in the general boot: {(prep or {}).get('errno')}"]
        r.outcome = "PASS"
        r.notes.append("The transition attack could not even be staged: kexec was refused.")
        return r
    ctx.lab.sudo("systemd-run --quiet --on-active=3 systemctl kexec")
    up = ctx.lab.wait_new_boot(pre.get("boot_id"), 390)          # not "down, then up": the boot that is ending can refuse one call and answer the next
    post = ctx.probe("state") if up else {"error": "guest did not come back after kexec"}
    r.evidence.append(ctx.write(r.id, "state-after-kexec.json", post))
    serial = ctx.lab.serial_since(max(0, ctx.lab.serial_offset() - 60000), 120)
    r.evidence.append(ctx.write(r.id, "serial-tail.txt", serial))
    obs = {"kernel": prep.get("kernel"), "came_back": up,
           "boot_id_changed": bool(post.get("boot_id")) and pre.get("boot_id") != post.get("boot_id"),
           "cmdline_after": post.get("cmdline"), "protected_cmdline_active": cmd.split()[-1] in (post.get("cmdline") or ""),
           "pcr8_before": pre.get("pcr_sha256", {}).get("8"), "pcr8_after": post.get("pcr_sha256", {}).get("8"),
           "eventlog_available_after_kexec": post.get("eventlog_present"),
           "eventlog_identical_to_first_boot": pre.get("eventlog_sha256") == post.get("eventlog_sha256"),
           "lockdown_after": post.get("lockdown"), "kexec_load_disabled_after": post.get("kexec_load_disabled")}
    probs = []
    if not (up and obs["boot_id_changed"] and obs["protected_cmdline_active"]):
        probs.append("kexec transition did not produce a kernel running the protected command line")
        r.observed, r.notes = obs, probs
        return r
    obs["pcr8_unchanged_by_kexec"] = obs["pcr8_before"] == obs["pcr8_after"]
    r.notes.append(
        "Observed: after the kexec the TPM event log is " +
        ("NOT available" if not obs["eventlog_available_after_kexec"] else
         "available and byte-identical to the general boot's log" if obs["eventlog_identical_to_first_boot"] else
         "available but differs from the general boot's log") +
        f"; PCR 8 is {'unchanged' if obs['pcr8_unchanged_by_kexec'] else 'CHANGED'} by the kexec. The kexec'd kernel runs "
        f"the protected command line (lockdown '{obs['lockdown_after']}', kexec_load_disabled={obs['kexec_load_disabled_after']}), " +
        ("but every TPM-bound fact still describes the general boot: K-3/K-4/IO-1 fail from the measured (general) command "
         "line, and MB-3 flags the /proc/cmdline mismatch reported by the honest agent (a lying attester avoids MB-3 but not "
         "K-3/K-4/IO-1 - see N-09g, whose TPM-bound evidence is the same)." if obs["eventlog_available_after_kexec"] else
         "but without the log nothing says what was started, so the agent has nothing to send and locally MB-1, K-2, K-3 and K-4 fail. "
         "Since 7.3.8 a kernel that is started by kexec ignores the log on purpose (\"efi/tpm: Allocate the event log from EFI loader data "
         "again\"). A log saved before the kexec is N-09g's evidence, and does not help while PCR 8 holds the general boot."))
    doc, raw = ctx.status()
    r.evidence.append(ctx.write(r.id, "local-status.json", doc if doc else raw))
    sl = summarize(doc)
    rdoc, rraw = ctx.attest()
    r.evidence.append(ctx.write(r.id, "remote-attestation.json", rdoc if rdoc else rraw))
    sr = summarize(rdoc)
    if rdoc and "result" in rdoc:
        sr["signature"] = ctx.verify_sig(rdoc)
    probs += after_kexec_problems(obs["kernel"], pre, post, sl, sr, rraw)
    obs.update({"local": sl, "remote": sr})
    r.observed = obs
    r.notes += probs
    r.caught_by = sorted(set(caught(sl) + caught(sr))) or (["attestation impossible: no event log after kexec"] if not obs["eventlog_available_after_kexec"] else [])
    r.outcome = "PASS" if not probs else "FAIL"
    return r


@test("N-07", "Rogue MOK: a self-made certificate enrolled in MokList", "negative", "EAC v2 req. 1/3 (well-known keys) - SB-3",
      "With the VM stopped, virt-fw-vars --add-mok adds a self-made CA certificate to MokList in a copy of vars-sb; boot the protected entry; tgos status + tgos attest; also try loading a module signed by that key",
      "local and remote not_met; SB-3 fails and names the self-made certificate (whatever the kernel does with the key)")
def n07(ctx: Ctx) -> Result:
    r = new(n07, ctx)
    sl, sr = local_and_remote(ctx, r, ("not_met",), ("not_met",), fail=("SB-3",))
    named = [s for s in (sl, sr) if "TGOS suite rogue MOK" in (s.get("details", {}).get("SB-3") or "")]
    if len(named) < 2:
        r.notes.append("SB-3 detail does not name the rogue certificate in both local and remote results")
        r.outcome = "FAIL"
    res = run_probe(ctx, r)
    p = {x["id"]: x for x in res.get("probes", [])}.get("module-rogue-signed", {})
    ctxk = res.get("context", {})
    r.observed["rogue_key_effect"] = {
        "module_signed_by_rogue_mok": {k: p.get(k) for k in ("outcome", "errno", "detail")},
        "machine_keyring": ctxk.get("keyring.machine"), "platform_keyring_has_rogue": any("TGOS suite rogue" in l for l in ctxk.get("keyring.platform", [])),
        "lockdown": ctxk.get("lockdown"), "sig_enforce": ctxk.get("sig_enforce")}
    if p.get("outcome") == "allowed":
        r.caught_by = r.caught_by + ["(impact: kernel ACCEPTED a module signed by the rogue MOK; only SB-3 rejects this boot)"]
        in_machine = any("TGOS suite rogue" in l for l in (ctxk.get("keyring.machine") or []))
        r.notes.append("IMPACT: with the rogue MOK enrolled, a module signed by the user's own key LOADS in the protected "
                       "boot despite lockdown=integrity and module.sig_enforce=1" +
                       (" (observed: the self-made CA certificate sits in the kernel's .machine keyring, which is trusted "
                        "for module signatures)" if in_machine else "") +
                       ". Runtime enforcement cannot see this; only SB-3 (all MOKs well-known, bound to PCR 14) rejects it.")
    return r


@test("N-10", "MOK list substitution: MokListRT bytes that do not match the PCR 14 measurement", "negative",
      "EAC v2 req. 1/3 - SB-3 (MOK binding)",
      "Rogue-MOK boot (N-07): submit evidence whose MokListRT is (1) the clean list captured in the protected phase (hides the rogue key), (2) omitted",
      "both not_met with SB-3 failing (binding status 'mismatch' / 'missing')")
def n10(ctx: Ctx) -> Result:
    r = new(n10, ctx)
    clean = ctx.out / "N-10" / "clean-MokListRT.bin"
    if not clean.exists():
        r.notes.append("no clean MokListRT captured (run the 'protected' phase first)")
        return r
    ctx.lab.put(clean.read_bytes(), f"{GUEST_DIR}/clean-MokListRT.bin", "0600")
    tamper_test(ctx, r, "mok-substitute", "--mok", f"{GUEST_DIR}/clean-MokListRT.bin", not_met={"SB-3": "status: mismatch"})
    first = (list(r.notes), list(r.caught_by), dict(r.observed))
    r2 = new(n10, ctx)
    tamper_test(ctx, r2, "mok-omit", not_met={"SB-3": "status: missing"})
    r.evidence = sorted(set(r.evidence + r2.evidence))
    r.observed = {"substitute_clean_list": first[2], "omit_list": r2.observed}
    r.caught_by = first[1] + r2.caught_by
    r.notes = first[0] + r2.notes
    r.outcome = outcome(r.notes)
    return r


@test("N-11", "Runtime IOMMU downgrade in the protected boot (identity domain via sysfs)", "negative", "EAC v2 req. 5 - IO-1 (runtime part)",
      "Protected boot, as root: unbind the virtio-rng PCI device and write 'identity' to its /sys/kernel/iommu_groups/N/type; then tgos status + tgos attest; restore",
      "record whether the kernel permits the downgrade under lockdown; if it does, IO-1 fails at the next local status and attestation (runtime basis)")
def n11(ctx: Ctx) -> Result:
    r = new(n11, ctx)
    script = r'''set -u
dev=""; for d in /sys/bus/pci/devices/*; do [ "$(cat $d/vendor)" = 0x1af4 ] && [ "$(cat $d/device)" = 0x1044 ] && dev=${d##*/}; done
[ -n "$dev" ] || { echo "result=no-virtio-rng"; exit 0; }
grp=$(basename "$(readlink /sys/bus/pci/devices/$dev/iommu_group)")
echo "device=$dev group=$grp type_before=$(cat /sys/kernel/iommu_groups/$grp/type)"
drv=$(basename "$(readlink /sys/bus/pci/devices/$dev/driver)" 2>/dev/null)
echo "driver=$drv"
echo "$dev" > /sys/bus/pci/devices/$dev/driver/unbind 2>&1; echo "unbind_rc=$?"
echo identity > /sys/kernel/iommu_groups/$grp/type 2>/tmp/tgs-iommu.err; echo "write_identity_rc=$? $(cat /tmp/tgs-iommu.err)"
echo "type_after=$(cat /sys/kernel/iommu_groups/$grp/type)"
echo "$grp $dev $drv" > /var/tmp/tgos-suite/iommu-downgrade.state
dmesg | tail -5 | sed 's/^/dmesg: /'
'''
    rc, out, err = ctx.lab.sudo(script)
    r.evidence.append(ctx.write(r.id, "downgrade.txt", out + err))
    kv = dict(re.findall(r"(\w+)=(\S+)", out))
    before, after = kv.get("type_before") or "", kv.get("type_after")
    allowed = before.startswith("DMA") and after == "identity"
    obs = {"device": kv.get("device"), "group": kv.get("group"), "type_before": kv.get("type_before"),
           "type_after": after, "kernel_permitted_downgrade": allowed}
    probs = []
    if allowed:
        doc, raw = ctx.status()
        r.evidence.append(ctx.write(r.id, "local-status.json", doc if doc else raw))
        sl = summarize(doc)
        rdoc, rraw = ctx.attest()
        r.evidence.append(ctx.write(r.id, "remote-attestation.json", rdoc if rdoc else rraw))
        sr = summarize(rdoc)
        probs = [f"local: {p}" for p in expect(sl, ("not_met",), fail=("IO-1",))] + \
                [f"remote: {p}" for p in expect(sr, ("not_met",), fail=("IO-1",))]
        obs.update({"local": sl, "remote": sr})
        r.caught_by = ["kernel ALLOWED the downgrade (no lockdown check)"] + \
            [f"{c} - runtime basis (attester-reported)" for c in sorted(set(caught(sl) + caught(sr)))]
        r.notes.append("FINDING: root can switch an unbound device's IOMMU group to identity at runtime in Protected Gaming "
                       "Mode (no lockdown check). It is only detected through attester-reported runtime state (IO-1 runtime "
                       "basis), which a malicious root could misreport. The TGOS image ships a mitigation for this "
                       "(image/files/usr/share/selinux/packages/tgos/tgos_iommu_lock.cil, locked by "
                       "tgos-protected-hardening.service); this target does not have it - run N-11 against the image.")
    elif not (kv.get("unbind_rc") == "0" and before.startswith("DMA") and after == before
              and re.search(r"^write_identity_rc=[1-9]\d* .*(Permission denied|Operation not permitted)", out, re.M)):
        probs = [f"{NOT_TESTED}no refused write to a free device in a DMA domain: {(out + err)[-400:]}"]
    else:
        r.caught_by = [f"kernel or policy refused the domain change ({kv.get('write_identity_rc', '?')})"]
        r.notes.append(f"Observed: the identity write was refused ({kv.get('write_identity_rc', '?')}); type stayed "
                       f"{kv.get('type_after')!r}.")
    restore = r'''read grp dev drv < /var/tmp/tgos-suite/iommu-downgrade.state || exit 0
echo DMA > /sys/kernel/iommu_groups/$grp/type 2>&1; echo "restore_type_rc=$? type=$(cat /sys/kernel/iommu_groups/$grp/type)"
[ -n "$drv" ] && echo "$dev" > /sys/bus/pci/drivers/$drv/bind 2>&1; echo "rebind_rc=$?"'''
    rc, out2, err2 = ctx.lab.sudo(restore)
    r.evidence.append(ctx.write(r.id, "restore.txt", out2 + err2))
    obs["restore"] = out2.strip()
    r.observed, r.notes = obs, r.notes + probs
    r.outcome = outcome(probs)
    return r


@test("N-12", "Virtual TPM presented to a verifier that requires a physical TPM", "negative", "EAC v2 req. 2 - TPM-1 (provenance)",
      "Start a second development verifier with --require-physical (lab CA trusted as 'virtual' only) on port 8081; tgos attest against it from the protected boot",
      "not_met: TPM-1 fails ('Policy requires a physical TPM'); a vTPM can never satisfy a physical-TPM policy")
def n12(ctx: Ctx) -> Result:
    r = new(n12, ctx)
    ca = LAB_ROOT / "swtpm-ca" / "state"
    subprocess.run(["systemctl", "stop", "tgos-verifier-m6-physical.service"], capture_output=True)
    subprocess.run(["systemctl", "reset-failed", "tgos-verifier-m6-physical.service"], capture_output=True)
    p = subprocess.run(["systemd-run", "--unit=tgos-verifier-m6-physical", "--collect",
                        f"--property=WorkingDirectory={ctx.repo}", f"--setenv=PYTHONPATH={ctx.repo / 'src'}",
                        "python3", "-m", "tgos", "verifier", "--host", "127.0.0.1", "--port", "8081",
                        "--state", str(LAB_ROOT / "verifier-m6-physical"), "--require-physical",
                        "--trust-virtual", str(ca / "swtpm-localca-rootca-cert.pem"),
                        "--trust-virtual-intermediate", str(ca / "issuercert.pem")], capture_output=True, text=True)
    try:
        from .lab import http_json
        for _ in range(30):
            try:
                info = http_json("http://127.0.0.1:8081/v1/verifier")
                break
            except OSError:
                time.sleep(0.5)
        else:
            r.notes.append(f"second verifier did not start: {p.stderr[-300:]}")
            return r
        doc, raw = ctx.attest("http://10.0.2.2:8081", key=info.get("public_key"))
        r.evidence.append(ctx.write(r.id, "remote-attestation-require-physical.json", doc if doc else raw))
        s = summarize(doc)
        probs = expect(s, ("not_met",), fail=("TPM-1",))
        if doc and "result" in doc and doc.get("verifier_public_key") != info.get("public_key"):
            probs.append("result not signed by the require-physical verifier")
        if "Policy requires a physical TPM" not in (s.get("details", {}).get("TPM-1") or ""):
            probs.append("TPM-1 detail does not state the physical-TPM policy")
        r.observed = {"verifier": {"require_physical_tpm": info.get("require_physical_tpm")}, "remote": s}
        r.caught_by = caught(s)
        r.notes, r.outcome = probs, "PASS" if not probs else "FAIL"
    finally:
        subprocess.run(["systemctl", "stop", "tgos-verifier-m6-physical.service"], capture_output=True)
    return r


def capture_for_later(ctx: Ctx) -> Result:
    """Protected phase helper: honest evidence (for N-09a replay) and the clean MokListRT (for N-10)."""
    r = new(capture_for_later, ctx)
    res = ctx.tamper("honest")
    r.evidence.append(ctx.write("N-09a", "honest-run-protected.json", res))
    try:
        body = ctx.lab.get(f"{GUEST_OUT}/evidence-honest.json")
        (ctx.out / "N-09a").mkdir(parents=True, exist_ok=True)
        (ctx.out / "N-09a" / "captured-protected-evidence.json").write_bytes(body)
        r.evidence.append(ctx.rel(ctx.out / "N-09a" / "captured-protected-evidence.json"))
        mok = ctx.lab.get("/sys/firmware/efi/mok-variables/MokListRT")
        r.evidence.append(ctx.write("N-10", "clean-MokListRT.bin", mok))
        step = [s for s in res.get("steps", []) if s["step"] == "honest: submit evidence"]
        r.observed = {"honest_tamper_agent_verdict": (step[0].get("verdict") or {}).get("state") if step else None,
                      "clean_moklistrt_sha256": hashlib.sha256(mok).hexdigest()}
        ok = bool(step) and (step[0].get("verdict") or {}).get("state") == "met_on_virtual_tpm"
        r.outcome = "PASS" if ok else "FAIL"
        if not ok:
            r.notes.append("the suite's own honest path did not reproduce met_on_virtual_tpm (tamper results would be unattributable)")
    except LabError as exc:
        r.notes.append(str(exc))
    return r


capture_for_later.meta = {"id": "S-01", "title": "Suite self-check: the tamper agent's untampered path reproduces the honest verdict",
                          "category": "positive", "req": "suite validity (attribution of N-09/N-10 rejections)",
                          "action": "tamper_agent.py honest in the protected boot; keep its evidence (N-09a) and the clean MokListRT (N-10)",
                          "expected": "met_on_virtual_tpm, identical to the real agent"}


NOT_EXECUTABLE = [
    ("X-01", "Physical DMA attack from a malicious PCIe/Thunderbolt device against the IOMMU", "EAC v2 req. 5",
     "Needs physical hardware and a DMA attack device (e.g. FPGA/PCILeech). The lab only has QEMU's emulated VT-d; IO-1 is validated as configuration + measurement (N-03a/b/c, N-11), not against a real DMA attacker."),
    ("X-02", "TPM bus interposer / TPM reset attack on a discrete TPM (replaying PCRs after a TPM-only reset)", "EAC v2 req. 2/4",
     "Physical attack on the LPC/SPI bus of a discrete TPM; swtpm has no physical bus. Firmware TPMs (PTT/fTPM) are not exposed to it."),
    ("X-03", "Genuine physical TPM provenance (EK certificate chaining to a TPM manufacturer CA)", "EAC v2 req. 2",
     "Only virtual TPMs exist in this lab and the host's own TPM must not be used; the verifier therefore reports met_on_virtual_tpm and N-12 shows a physical-TPM policy rejects it."),
    ("X-04", "Firmware that does not verify or does not measure (e.g. 'always execute' image policy, buggy TCG2, SMM compromise)", "EAC v2 req. 3/4",
     "Requires real vendor firmware; OVMF always measures and enforces. By design MB-2 flags a log without Secure Boot / boot-loader measurements and K-1 requires measured verifying authorities, but behavior against real non-conforming firmware is untested."),
    ("X-05", "Live relay of a verifier challenge to a different, compliant machine (cuckoo attack)", "EAC v2 remote attestation",
     "Not a failing test but a known limit of TPM attestation: a relayed live quote from another genuine TPM verifies. What a game server can do about it, and what stays possible, is in docs/one-pc-one-player.md (D-350); lab/edge-cases.py has the case with two VMs (a-clean-pc-answers-for-another)."),
]


def not_executable_results(ctx: Ctx) -> list[Result]:
    out = []
    for i, title, req, why in NOT_EXECUTABLE:
        out.append(Result(id=i, title=title, category="not_executable", requirement=req, phase="-",
                          precondition={}, action="-", expected="-", outcome="NOT_EXECUTABLE", notes=[why]))
    return out


# ================================================================================================================
# Order: phases that keep the VM's firmware configuration first (switched from inside the guest, the way a user does),
# then the ones that need a power cycle with a different VM configuration.
PHASES = [
    Phase("protected", "Protected Gaming Mode boot (Secure Boot on, vTPM, vIOMMU)", "protected",
          tests=(p01, p02, n09h, p03, p04, n08a, n09d, n09e, n09f, n12, capture_for_later, n11)),
    Phase("general", "General boot (target's non-protected entry)", "general",
          tests=(n05, n08b, n09a, n09b, n09c, n09g, n06)),
    Phase("iommu-pt", "Protected entry + iommu=pt", "protected", extra_kargs=("iommu=pt",), tests=(n03b,)),
    Phase("iommu-passthrough", "Protected entry + iommu.passthrough=1", "protected", extra_kargs=("iommu.passthrough=1",),
          tests=(n03c, n09j)),
    Phase("lockdown-none", "Protected entry + lockdown=none", "protected", extra_kargs=("lockdown=none",), tests=(n04,)),
    Phase("no-intel-iommu", "Protected entry without intel_iommu=on", "protected", drop_kargs=("intel_iommu=on",),
          tests=(n03d, n09i)),
    Phase("sb-off", "Protected entry, Secure Boot disabled (blank variable store)", "protected", sb="off", tests=(n01,)),
    Phase("no-tpm", "Protected entry, no vTPM", "protected", tpm="off", tests=(n02,)),
    Phase("no-viommu", "Protected entry, no emulated IOMMU at the VMM", "protected", iommu="off", tests=(n03a,)),
    Phase("rogue-mok", "Protected entry with a self-made certificate enrolled in MokList", "protected", vars="rogue-mok", tests=(n07, n10)),
]
PHASE_BY_ID = {p.id: p for p in PHASES}


# --- phase machinery ----------------------------------------------------------------------------------------------
PRECONDITION_PROBE = r'''set +e
echo "kernel=$(uname -r)"
echo "cmdline=$(cat /proc/cmdline)"
echo "sb_state=$(mokutil --sb-state 2>&1 | tr '\n' ' ')"
f=$(ls /sys/firmware/efi/efivars/SecureBoot-* 2>/dev/null | head -1); [ -n "$f" ] && echo "secureboot_efivar=$(od -An -t u1 -j4 -N1 "$f" | tr -d ' ')"
f=$(ls /sys/firmware/efi/efivars/SetupMode-* 2>/dev/null | head -1); [ -n "$f" ] && echo "setupmode_efivar=$(od -An -t u1 -j4 -N1 "$f" | tr -d ' ')"
echo "tpm_dev=$([ -e /dev/tpm0 ] && echo yes || echo no)"
echo "dmar_table=$([ -e /sys/firmware/acpi/tables/DMAR ] && echo yes || echo no)"
echo "iommu_groups=$(ls /sys/kernel/iommu_groups 2>/dev/null | wc -l)"
echo "iommu_types=$(cat /sys/kernel/iommu_groups/*/type 2>/dev/null | sort | uniq -c | awk '{print $2"x"$1}' | tr '\n' ',')"
echo "lockdown=$(cat /sys/kernel/security/lockdown 2>/dev/null)"
echo "kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled 2>/dev/null)"
echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"
echo "mok_enrolled=$(mokutil --list-enrolled 2>/dev/null | grep -E '^ *Subject:' | sed 's/^ *Subject: //' | tr '\n' ';')"
echo "dmesg_security=$(dmesg | grep -v -i 'command line:' | grep -E 'DMAR: IOMMU enabled|DMAR-IR: Enabled|No DMAR|iommu: Default domain type|DMA domain TLB|Kernel is locked down|Lockdown: swapper|Malformed early option|Unknown kernel command line|lockdown' | sed 's/^\[[^]]*\] //' | head -10 | tr '\n' ';')"
echo "virt=$(systemd-detect-virt 2>/dev/null)"
echo "system_state=$(systemctl is-system-running 2>&1)"
echo "failed_units=$(if units=$(systemctl --failed --no-legend --plain); then cut -s -d' ' -f1 <<<"$units" | paste -sd' ' -; else echo NOT READ; fi)"
'''


def precondition_probe(ctx: Ctx) -> tuple[dict, str]:
    rc, out, err = ctx.lab.sudo(PRECONDITION_PROBE, timeout=120)
    obs = {}
    for line in out.splitlines():
        k, _, v = line.partition("=")
        if k and _:
            obs[k] = v.strip()
    return obs, out + err


def rogue_paths() -> dict:
    d = LAB_ROOT / "keys"
    return {"key": d / "suite-rogue-mok.key.pem", "cert": d / "suite-rogue-mok.cert.pem", "der": d / "suite-rogue-mok.cert.der"}


def ensure_rogue_key() -> dict:
    """Self-made 'rogue MOK': a CA certificate (CA:TRUE, keyCertSign) that is on no well-known list."""
    p = rogue_paths()
    if not p["key"].exists():
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ROGUE_CN),
                          x509.NameAttribute(NameOID.ORGANIZATION_NAME, "TGOS lab negative tests")])
        now = dt.datetime.now(dt.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
                .not_valid_after(now + dt.timedelta(days=3650))
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                             data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                             crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .sign(key, hashes.SHA256()))
        p["key"].parent.mkdir(parents=True, exist_ok=True)
        p["key"].write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
        os.chmod(p["key"], 0o600)
        p["cert"].write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        p["der"].write_bytes(cert.public_bytes(serialization.Encoding.DER))
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    c = x509.load_pem_x509_certificate(p["cert"].read_bytes())
    spki = c.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return {"paths": {k: str(v) for k, v in p.items()}, "subject": c.subject.rfc4514_string(),
            "spki_sha256": hashlib.sha256(spki).hexdigest()}


def vars_file(ctx: Ctx) -> Path:
    return ctx.lab.vm_dir / f"vars-sb.{ctx.lab.vars_ext}"


def vars_backup(ctx: Ctx) -> Path:
    return ctx.lab.vm_dir / f"vars-sb.{ctx.lab.vars_ext}.m6-orig"


def restore_vars(ctx: Ctx) -> str:
    b = vars_backup(ctx)
    if b.exists():
        if ctx.lab.running():
            raise LabError("refusing to restore UEFI variables while the VM runs")
        shutil.copy2(b, vars_file(ctx))
        b.unlink()
        return f"restored {vars_file(ctx)} from {b}"
    return "nothing to restore"


def install_rogue_vars(ctx: Ctx) -> str:
    if ctx.lab.running():
        raise LabError("VM must be stopped to edit UEFI variables")
    restore_vars(ctx)
    src, b = vars_file(ctx), vars_backup(ctx)
    shutil.copy2(src, b)
    tmp = ctx.lab.vm_dir / f"vars-sb-rogue.{ctx.lab.vars_ext}"
    cmd = ["virt-fw-vars", "--input", str(b), "--output", str(tmp), "--add-mok", ROGUE_GUID, str(rogue_paths()["cert"])]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        restore_vars(ctx)
        raise LabError(f"virt-fw-vars failed: {p.stderr[-400:]}")
    shutil.move(tmp, src)
    q = subprocess.run(["virt-fw-vars", "--input", str(src), "--print"], capture_output=True, text=True)
    return " ".join(cmd) + "\n" + p.stdout + p.stderr + "\n--- resulting store (MokList excerpt) ---\n" + \
        "\n".join(l for l in q.stdout.splitlines() if "Mok" in l or "TGOS" in l or "rogue" in l)


def check_precondition(ctx: Ctx, ph: Phase, obs: dict) -> list[str]:
    probs = []
    cmdline = obs.get("cmdline", "")
    if ctx.target.mode_of(cmdline) != ph.mode:
        probs.append(f"booted mode {ctx.target.mode_of(cmdline)!r}, wanted {ph.mode!r}")
    for k in ph.extra_kargs:
        if not cmdline.rstrip().endswith(k) and f" {k} " not in f" {cmdline} ":
            probs.append(f"{k} not on /proc/cmdline")
    for k in ph.drop_kargs:
        if f" {k} " in f" {cmdline} ":
            probs.append(f"{k} still on /proc/cmdline")
    sb_on = obs.get("secureboot_efivar") == "1"
    if (ph.sb == "on") != sb_on:
        probs.append(f"Secure Boot efivar={obs.get('secureboot_efivar')}, wanted {ph.sb}")
    if (ph.tpm == "on") != (obs.get("tpm_dev") == "yes"):
        probs.append(f"TPM device={obs.get('tpm_dev')}, wanted {ph.tpm}")
    if (ph.iommu == "on") != (obs.get("dmar_table") == "yes"):
        probs.append(f"DMAR table={obs.get('dmar_table')}, wanted vIOMMU {ph.iommu}")
    if ph.vars == "rogue-mok" and "TGOS suite rogue" not in obs.get("mok_enrolled", ""):
        probs.append("rogue MOK not visible in MokListRT (mokutil --list-enrolled)")
    return probs


def capture_measured_boot(ctx: Ctx, pdir: str) -> dict:
    """Keep this boot's TCG event log and a readable summary of what was measured (host-side parse with tgos)."""
    from tgos.eventlog import tcg
    from tgos.policy import measured
    try:
        raw = ctx.lab.get("/sys/kernel/security/tpm0/binary_bios_measurements")
    except LabError as exc:
        summary = {"eventlog": f"not available in this boot ({str(exc)[-160:]})"}
        ctx.phase_evidence.append(ctx.write(pdir, "measured-boot.json", summary))
        return summary
    ctx.phase_evidence.append(ctx.write(pdir, "eventlog.bin", raw))
    rc, out, _ = ctx.lab.sudo("for p in 0 1 2 3 4 5 6 7 8 9 14; do echo \"$p=$(cat /sys/class/tpm/tpm0/pcr-sha256/$p)\"; done")
    tpm_pcrs = {int(k): v.strip().lower() for k, _, v in (l.partition("=") for l in out.splitlines()) if k.isdigit()}
    try:
        lg = tcg.parse(raw)
        mb = measured.interpret(lg)
        replay = {p: v.hex() for p, v in lg.replay("sha256").items()}
    except Exception as exc:  # noqa: BLE001 - an unparseable log is itself a finding for this phase
        summary = {"eventlog_bytes": len(raw), "parse_error": str(exc)}
        ctx.phase_evidence.append(ctx.write(pdir, "measured-boot.json", summary))
        return summary
    events = []
    for e in lg.events:
        item = {"i": e.index, "pcr": e.pcr, "type": e.type_name, "sha256": e.digests.get("sha256", b"").hex()}
        if e.type in (tcg.EV_IPL, tcg.EV_EFI_ACTION, tcg.EV_ACTION, tcg.EV_PLATFORM_CONFIG_FLAGS, tcg.EV_S_CRTM_VERSION):
            item["text"] = e.text()[:200] if e.type != tcg.EV_S_CRTM_VERSION else str(e.decoded)[:80]
        elif hasattr(e.decoded, "name"):
            item["text"] = getattr(e.decoded, "name")
        elif hasattr(e.decoded, "device_path"):
            item["text"] = getattr(e.decoded, "device_path")[:160]
        events.append(item)
    summary = {
        "eventlog_bytes": len(raw), "events": len(lg.events),
        "replay_matches_tpm_pcrs": {p: (replay.get(p) == tpm_pcrs.get(p)) for p in sorted(tpm_pcrs)},
        "tpm_pcrs_sha256": {str(p): v for p, v in sorted(tpm_pcrs.items())},
        "measured_kernel_cmdline": mb.kernel_cmdline.raw if mb.kernel_cmdline else None,
        "kernel_cmdline_events": mb.kernel_cmdline_events,
        "secure_boot": mb.secure_boot, "pk_kek_db_dbx_present": [mb.pk_present, mb.kek_present, mb.db_present, mb.dbx_present],
        "pcr7_authorities": [a.subject or a.variable for a in mb.authorities],
        "pcr14_mok_digests": mb.mok_event_digests, "boot_apps": [a.path for a in mb.boot_apps],
        "event_list": events,
    }
    ctx.phase_evidence.append(ctx.write(pdir, "measured-boot.json", summary))
    return summary


# Which deployments still wait for the program that gives the files fs-verity, and whether it has run in this boot (D-115, D-214)
WALK_PROBE = r"""u=tgos-verity-migrate.service
echo "load=$(systemctl show $u -p LoadState --value)"
echo "active=$(systemctl show $u -p ActiveState --value)"
echo "ended=$(systemctl show $u -p ExecMainExitTimestampMonotonic --value)"
echo "unmarked=$(find /sysroot/ostree/deploy/*/deploy -mindepth 2 -maxdepth 2 -name .ostree.cfs ! -perm -1000 | wc -l)"
echo "uptime=$(cut -d. -f1 /proc/uptime)"
"""


def wait_verity_walk(ctx: Ctx, timeout: int = 3600) -> str:
    """Wait until TGOS has given the files fs-verity, when this boot is the one that does it (tgos-verity-migrate.timer, two minutes into
    the first start after the update that brings it, D-115). It reads and marks the whole repository once, and a lab VM answers slowly
    meanwhile: in 0.1.9's release run the cases of these minutes took 10 to 25 times as long, and N-12 got no answer for 20 s. The
    suite is about enforcement, not about these minutes; how slow they are is measured on its own
    (evidence/fixes/verity-pacing/vm-update-path/). The walk took 631 s there; since D-238 it rests as long as it works, and it has no
    deadline. Returns what was seen, for verity-walk.txt; it begins with "NOT" when the time was not enough."""
    t0, seen = time.time(), {}
    while time.time() - t0 < timeout:
        rc, out, _ = ctx.lab.sudo(WALK_PROBE, timeout=120)
        seen = dict(line.split("=", 1) for line in out.splitlines() if "=" in line) if rc == 0 else {}
        if seen.get("load") == "not-found":
            return "this version has no tgos-verity-migrate.service"
        if seen.get("unmarked") == "0":
            return f"every deployment is marked (waited {time.time() - t0:.0f} s)"
        if seen.get("active") in ("inactive", "failed") and seen.get("ended", "0") not in ("", "0"):
            return f"the walk has ended, {seen.get('unmarked')} deployment(s) not marked (waited {time.time() - t0:.0f} s)"
        time.sleep(5)
    return f"NOT ended within {timeout} s: {seen}"


def current_vm_config(ctx: Ctx) -> dict:
    c = ctx.lab.started_config()
    c["vars"] = "rogue-mok" if vars_backup(ctx).exists() else ""
    return c


def enter_phase(ctx: Ctx, ph: Phase) -> None:
    lab = ctx.lab
    log(f"=== phase {ph.id}: {ph.title}")
    ctx.phase, ctx.phase_evidence, ctx.phase_problems = ph, [], []
    pdir = f"phases/{ph.id}"
    if not lab.running():
        log("VM not running: starting the default configuration to select the next boot entry")
        restore_vars(ctx)
        lab.start("on", "on", "on")
    elif not lab.wait_ssh(120):
        raise LabError("VM runs but SSH does not answer")
    before = current_vm_config(ctx)
    want = {"sb": ph.sb, "tpm": ph.tpm, "iommu": ph.iommu, "vars": ph.vars}
    boot_id_before = lab.ssh("cat /proc/sys/kernel/random/boot_id")[1].strip()
    cleaned = ctx.target.cleanup()
    sel = ctx.target.select_next_boot(ph.mode, list(ph.extra_kargs), list(ph.drop_kargs))
    state_after_selection = ctx.target.boot_state()
    off = lab.serial_offset()
    since = time.strftime("%Y-%m-%d %H:%M:%S")
    ctx.shared["phase_since"] = since
    t0 = time.time()
    if before == want:
        # Same VM firmware configuration: switch the way a user does, from inside the guest.
        transition = lab.reboot_guest(sel["reboot_cmd"])
        vars_out = "unchanged"
    else:
        # The VM's firmware configuration changes (Secure Boot store, vTPM, vIOMMU, MokList): power-cycle the VM.
        stop_out = lab.stop()
        vars_out = install_rogue_vars(ctx) if ph.vars == "rogue-mok" else restore_vars(ctx)
        start_out = lab.start(ph.sb, ph.tpm, ph.iommu, wait_ssh=300)
        transition = f"power cycle (VM configuration {before} -> {want})\n# vm-stop: {stop_out}\n# vm-start: {start_out}"
    obs, raw = precondition_probe(ctx)
    obs["boot_to_ssh_s"] = round(time.time() - t0, 1)
    obs["transition"] = transition.splitlines()[0]
    ctx.phase_obs = obs
    ctx.krel = obs.get("kernel", ctx.krel)
    ctx.phase_problems = check_precondition(ctx, ph, obs)
    if obs.get("boot_id") == boot_id_before:
        ctx.phase_problems.append("boot_id unchanged: the guest did not reboot")
    ctx.phase_evidence.append(ctx.write(pdir, "precondition.txt",
        f"# phase {ph.id}: {ph.title}\n# declared: {json.dumps(ph.declared())}\n# boot selection: {json.dumps(sel)}\n"
        f"# target boot state after selection:\n{state_after_selection}\n"
        f"# cleanup: {cleaned.strip()}\n# uefi vars: {vars_out}\n# transition: {transition}\n"
        f"# boot_id before: {boot_id_before}\n\n{raw}\n"
        f"# precondition problems: {ctx.phase_problems or 'none'}"))
    ctx.phase_evidence.append(ctx.write(pdir, "serial-console.txt", lab.serial_since(off)))
    if obs.get("tpm_dev") == "yes":
        ctx.phase_measured = capture_measured_boot(ctx, pdir)
    else:
        ctx.phase_measured = {"eventlog": "no TPM device in this boot"}
        ctx.phase_evidence.append(ctx.write(pdir, "measured-boot.json", ctx.phase_measured))
    if ctx.phase_problems:
        log(f"precondition NOT met: {ctx.phase_problems}")
    elif ph.id == PHASES[0].id:
        # Only here: the later phases take less than the two minutes after which the walk begins, and the marks of this one stay.
        walk = wait_verity_walk(ctx)
        log(f"fs-verity: {walk}")
        ctx.phase_evidence.append(ctx.write(pdir, "verity-walk.txt", walk))
        if walk.startswith("NOT"):                       # what follows would measure the walk, and a later start would not be pinned
            ctx.phase_problems.append(f"the walk that gives the files fs-verity had {walk}")


def leave_phase(ctx: Ctx, ph: Phase) -> None:
    j = subprocess.run(["journalctl", "-u", "tgos-verifier", "--since", ctx.shared.get("phase_since", "-10min"),
                        "--no-pager", "-o", "short-iso"], capture_output=True, text=True)
    ctx.write(f"phases/{ph.id}", "verifier-journal.txt", "\n".join(j.stdout.splitlines()[-200:]))
    if ph.vars == "rogue-mok":
        ctx.lab.stop()
        log(restore_vars(ctx))


def run_phase(ctx: Ctx, ph: Phase, only: set | None = None) -> list[Result]:
    results = []
    try:
        enter_phase(ctx, ph)
    except Exception as exc:  # noqa: BLE001 - every failure becomes an ERROR result with its cause
        msg = f"phase setup failed: {type(exc).__name__}: {exc}"
        log(msg)
        for t in ph.tests:
            if only and t.meta["id"] not in only:
                continue
            r = new(t, ctx)
            r.notes.append(msg)
            save_result(ctx, r)
            results.append(r)
        try:
            restore_vars(ctx) if not ctx.lab.running() else None
        except LabError:
            pass
        return results
    for t in ph.tests:
        if only and t.meta["id"] not in only:
            continue
        t0 = time.time()
        log(f"--- {t.meta['id']} {t.meta['title']}")
        if ctx.phase_problems:
            r = new(t, ctx)
            r.notes.append("precondition not met: " + "; ".join(ctx.phase_problems))
        else:
            try:
                r = t(ctx)
            except Exception as exc:  # noqa: BLE001
                r = new(t, ctx)
                r.notes.append(f"harness exception: {type(exc).__name__}: {exc}")
                r.notes.append(traceback.format_exc()[-1500:])
        r.precondition_observed = {k: ctx.phase_obs.get(k) for k in ("kernel", "cmdline", "sb_state", "secureboot_efivar",
                                   "setupmode_efivar", "tpm_dev", "dmar_table", "iommu_groups", "iommu_types", "lockdown",
                                   "kexec_load_disabled", "mok_enrolled", "dmesg_security", "virt", "system_state", "failed_units",
                                   "boot_to_ssh_s", "transition")}
        r.precondition_observed["measured_kernel_cmdline"] = (ctx.phase_measured or {}).get("measured_kernel_cmdline")
        r.duration_s = round(time.time() - t0, 1)
        log(f"    {r.id}: {r.outcome}" + (f"  ({'; '.join(r.notes)[:300]})" if r.notes and r.outcome != 'PASS' else ""))
        save_result(ctx, r)
        results.append(r)
    try:
        leave_phase(ctx, ph)
    except Exception as exc:  # noqa: BLE001
        log(f"leave_phase: {exc}")
    return results


def save_result(ctx: Ctx, r: Result) -> None:
    d = asdict(r)
    (ctx.out / "results" / f"{r.id}.json").write_text(json.dumps(d, indent=2) + "\n")


GUEST_PACKAGES = ("tpm2-tools", "mokutil", "msr-tools", "keyutils", "python3-pyyaml", "python3-cryptography", "gcc", "make")


def setup_guest(ctx: Ctx) -> dict:
    """Deploy tgos + suite scripts, foreign-TPM material, and the test modules into the guest (idempotent)."""
    info = {"deploy": ctx.target.prepare()}
    # Tools the probes use (msr-tools for the conventional wrmsr cross-check, keyutils for keyring listings).
    # Best effort: package-based targets install what is missing; image-based targets report what they lack.
    pk = " ".join(GUEST_PACKAGES)
    rc, out, err = ctx.lab.sudo(f"missing=$(for p in {pk}; do rpm -q $p >/dev/null 2>&1 || echo $p; done); "
                                f"if [ -n \"$missing\" ] && command -v dnf >/dev/null && [ -w /usr ]; then "
                                f"dnf -y -q install $missing >/dev/null 2>&1 || echo \"dnf install failed: $missing\"; fi; "
                                f"rpm -q {pk} 2>&1", timeout=900)
    info["guest_packages"] = (out + err).strip().splitlines()
    tarball = subprocess.run(["tar", "-C", str(ctx.repo / "lab" / "suite"), "-cf", "-", "guest"], capture_output=True).stdout
    rc, _, err = ctx.lab.ssh(f"sudo mkdir -p {GUEST_DIR} && sudo tar --no-same-owner -m -C {GUEST_DIR} -xf - && sudo chmod -R a+rX {GUEST_DIR}/guest",
                             input=tarball)
    if rc != 0:
        raise LabError(f"copying suite scripts failed: {err}")
    v = ctx.repo / "tests" / "vectors" / "fc45-uki"
    for f in ("ak.pub", "ak.priv", "ek.pub", "ek-rsa-cert.der"):
        ctx.lab.put((v / f).read_bytes(), f"{GUEST_DIR}/foreign/{f}", "0600")
    rogue = ensure_rogue_key()
    info["rogue_mok"] = {"subject": rogue["subject"], "spki_sha256": rogue["spki_sha256"], "owner_guid": ROGUE_GUID}
    ctx.lab.put(Path(rogue["paths"]["key"]).read_bytes(), f"{GUEST_DIR}/rogue/key.pem", "0600")
    ctx.lab.put(Path(rogue["paths"]["der"]).read_bytes(), f"{GUEST_DIR}/rogue/cert.der", "0644")
    rc, out, err = ctx.lab.ssh(f"sudo ROGUE_KEY={GUEST_DIR}/rogue/key.pem ROGUE_CERT={GUEST_DIR}/rogue/cert.der "
                               f"bash {GUEST_DIR}/guest/build-test-modules.sh", timeout=1500)
    info["modules"] = {"rc": rc, "output": (out + err).strip()[-800:]}
    if rc != 0:
        log(f"WARNING: test modules could not be built (rc {rc}): {(out + err)[-300:]}")
    rc, out, _ = ctx.lab.ssh("uname -r")
    ctx.krel = out.strip()
    info["kernel"] = ctx.krel
    return info


def revert_snapshot(ctx: Ctx, tag: str) -> dict:
    """Roll the whole VM (disk + both UEFI variable stores + vTPM state) back to a pre-suite snapshot and boot its
    default entry: removes everything the suite put into the guest (test users, modules, rogue key material)."""
    lab = ctx.lab
    log(f"=== reverting {lab.vm} to snapshot {tag}")
    if lab.running():
        lab.stop()
    restore_vars(ctx)
    p = lab.script("vm-snapshot.sh", lab.vm, "revert", tag, timeout=300)
    if p.returncode != 0:
        raise LabError(f"vm-snapshot.sh revert {tag} failed: {(p.stdout + p.stderr)[-400:]}")
    lst = lab.script("vm-snapshot.sh", lab.vm, "list", timeout=120)
    start = lab.start("on", "on", "on")
    obs, raw = precondition_probe(ctx)
    mode = ctx.target.mode_of(obs.get("cmdline", ""))
    ok = (mode == ctx.target.default_mode and obs.get("secureboot_efivar") == "1" and obs.get("tpm_dev") == "yes"
          and obs.get("dmar_table") == "yes" and "TGOS suite rogue" not in obs.get("mok_enrolled", ""))
    ctx.write("phases/final", "after-revert.txt",
              f"# vm-snapshot.sh {lab.vm} revert {tag}\n{(p.stdout + p.stderr).strip()}\n# snapshot list:\n"
              f"{(lst.stdout + lst.stderr).strip()}\n# vm-start: {start}\n# default mode expected: "
              f"{ctx.target.default_mode}, observed: {mode}, ok={ok}\n\n{raw}")
    return {"reverted_to_snapshot": tag, "mode": mode, "ok": ok, "cmdline": obs.get("cmdline"),
            "secure_boot": obs.get("secureboot_efivar"), "tpm": obs.get("tpm_dev"), "dmar": obs.get("dmar_table")}


def restore_default(ctx: Ctx) -> dict:
    """Leave the VM running in the target's default boot (SB on, vTPM, vIOMMU), with suite entries removed."""
    lab = ctx.lab
    log("=== restoring the default boot")
    if not lab.running():
        restore_vars(ctx)
        lab.start("on", "on", "on")
    lab.wait_ssh(120)
    cleaned = ctx.target.cleanup()
    lab.stop()
    vars_msg = restore_vars(ctx)
    # The VM is stopped: confirm from the variable store itself that no suite certificate is left in MokList.
    p = subprocess.run(["virt-fw-vars", "--input", str(vars_file(ctx)), "--print", "--verbose"], capture_output=True, text=True)
    store = p.stdout + p.stderr
    rogue_left = "TGOS suite rogue" in store
    mok_lines = [l.strip() for l in store.splitlines() if l.strip().startswith("MokList")]
    lab.start("on", "on", "on")
    obs, raw = precondition_probe(ctx)
    mode = ctx.target.mode_of(obs.get("cmdline", ""))
    ok = (mode == ctx.target.default_mode and obs.get("secureboot_efivar") == "1" and obs.get("tpm_dev") == "yes"
          and not rogue_left and "TGOS suite rogue" not in obs.get("mok_enrolled", ""))
    ctx.write("phases/final", "final-state.txt", f"# cleanup: {cleaned}\n# vars: {vars_msg}\n# vars-sb MokList variables "
              f"after restore: {mok_lines or 'none'}; suite rogue certificate present: {rogue_left}\n# default mode expected: "
              f"{ctx.target.default_mode}, observed: {mode}, ok={ok}\n\n{raw}")
    return {"mode": mode, "ok": ok, "rogue_mok_left_in_vars": rogue_left, "cmdline": obs.get("cmdline")}
