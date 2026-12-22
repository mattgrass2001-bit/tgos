#!/usr/bin/env python3
"""The security suite's tests that need no restart, on the real PC that this runs on (docs/physical-validation.md, step 5).

  sudo python3 -B lab/suite/physical.py --out DIR [--only N-08a,P-03,...]

Protected Gaming Mode must be on. Each test is the attack of the suite's test with the same number (tests/system/securitysuite/cases.py), judged at least as
strictly as the suite does, with the suite's guest programs (lab/suite/guest) and the TGOS that is installed on the PC. A letter p at the end of a number marks a test
that the suite does in the general boot or with a rogue key enrolled, and that is done here in the protected boot.
The installed TGOS also serves as the verifier (127.0.0.1, physical TPM required), as the user who called sudo, for the time of the tests.

What it changes on the PC, and puts back:
  * SYSCTL sets kernel.dmesg_restrict to 0 for a moment; tgos-protected-sysctl.service puts it back.
  * The TPM: keys are loaded for a moment and quotes are signed. Nothing is stored in it or cleared, and no password is tried. Its lockout counter, its stored
    keys and its NV indices are counted before and after. TGOS's own files in /var/lib/tgos stay as they are: the tests use a copy of its old shared signing key, which only the malicious agent uses since E-380; tgos attest makes its own per-verifier keys in the copy.
Not done here: taking a device away from its IOMMU group (N-11), because a PC has no spare device for it, and everything that needs a restart.

N-08a runs only if --only names it, because it leaves traces until the next restart. It tries to load three small modules that the kernel must refuse. The
kernel still enters them into its list of measured files (IMA, PCR 10), one of them as "rogue", and every attestation until then sends that list. Nobody knows
what an anti-cheat makes of it. So run it as the last thing before a restart, and start no game in between; physical_restarts.py does it that way. (A kernel
that takes one of the modules gets it removed again, but stays marked as tainted. The system's log keeps its lines about them after the restart too.)

DIR/raw holds everything, with the TPM's certificate and keys: it stays private (only root can read it). DIR/summary.json and DIR/summary.txt are made for
publishing; read them first all the same.
"""
from __future__ import annotations

import argparse
import base64
import copy
import datetime as dt
import grp
import json
import os
import pwd
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GUEST = Path(__file__).resolve().parent / "guest"
VEC = REPO / "tests" / "vectors" / "fc45-uki"                      # the keys of another TPM (a lab VM's)
TGOS = Path("/usr/lib/tgos")                                       # the installed version is the one under test, not the repository's
sys.path[:0] = [str(TGOS / "src"), str(REPO), str(GUEST)]
STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
RESULTS: list[dict] = []
RETRY_WAIT = 5                                                     # s before a second try of an attestation without a result


def sh(*cmd, timeout: int = 900, env: dict | None = None, check: bool = False, group: bool = False) -> subprocess.CompletedProcess:
    """group: in a process group of its own, so that Ctrl+C or a closed terminal reaches only this program, not the command (physical_restarts.py, E-179)."""
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, env=dict(os.environ, **(env or {})),
                       **({"process_group": 0} if group else {}))
    if check and p.returncode:
        raise RuntimeError(f"{cmd[0]}: exit {p.returncode}: {(p.stdout + p.stderr).strip()[-600:]}")
    return p


def clean(x):
    """The summary is made for publishing: no path that names the owner, in any text of a list or a dict either."""
    if isinstance(x, (list, tuple)):
        return [clean(i) for i in x]
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if not isinstance(x, str):
        return x
    user = os.environ["SUDO_USER"]; home = pwd.getpwnam(user).pw_dir
    for a, b in ((str(REPO), "REPO"), (os.path.realpath(home), "~"), (home, "~")):
        x = x.replace(a, b)
    return re.sub(rf"\b{re.escape(user)}\b", "USER", x)


def add(tid: str, what: str, expected: str, problems: list[str], caught: list[str], observed=None) -> None:
    problems, caught, observed = clean([problems, caught, observed or {}])
    RESULTS.append({"id": tid, "attack": what, "expected": expected, "outcome": "FAIL" if problems else "PASS", "caught_by": caught, "problems": problems, "observed": observed})
    print(f"{'FAIL' if problems else 'PASS'}  {tid:8} {what}" + "".join(f"\n        {x}" for x in problems or caught), flush=True)


class Pc:
    def __init__(self, out: Path):
        self.out, self.raw = out, out / "raw"
        self.user = pwd.getpwnam(os.environ["SUDO_USER"])
        self.two_users = ("nobody", self.user.pw_name)   # the probe starts processes of these two, each with the group of the same name
        self.trust = ["--require-physical", "--trust-physical-dir", str(TGOS / "data/tpm-roots/physical"), "--physical-intermediates-dir", str(TGOS / "data/tpm-roots/intermediates")]
        self.verifier = self.proc = self.pubkey = None

    def save(self, name: str, data) -> Path:
        p = self.raw / name
        p.write_text(data if isinstance(data, str) else json.dumps(data, indent=1))
        return p

    def start_verifier(self) -> None:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        state = Path(tempfile.mkdtemp(prefix="tgos-verifier-")); os.chown(state, self.user.pw_uid, self.user.pw_gid)
        self.state = state
        cmd = ["tgos", "verifier", "--host", "127.0.0.1", "--port", str(port), "--state", str(state), *self.trust]
        self.proc = subprocess.Popen(cmd, cwd="/", env={"PATH": "/usr/bin:/bin"}, user=self.user.pw_uid, group=self.user.pw_gid, extra_groups=[],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.verifier = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"{self.verifier}/v1/verifier", timeout=2) as r:
                    self.pubkey = json.load(r)["public_key"]
                return
            except OSError:
                time.sleep(0.2)
        raise RuntimeError("the development verifier did not start")

    def stop_verifier(self) -> None:
        if self.proc:
            self.proc.terminate(); self.proc.wait(timeout=20); shutil.rmtree(self.state, ignore_errors=True)

    def status(self) -> dict:
        return json.loads(sh("tgos", "status", "--json").stdout)

    def attest(self, name: str) -> dict:
        # The verifier runs as the user who called sudo, not as root. Since 0.1.8 the agent sends nothing to a plain-http
        # loopback socket that is not root's unless plain http is allowed (audit L-1, D-070); for this run that is the
        # operator's choice. An installed 0.1.5 to 0.1.7 takes --allow-insecure-http too (it is in their `tgos attest`).
        # One more try when there is no result: a kernel module that loads between the TPM's reading of the PCRs and its quote makes the quote not match them
        # (safety review of physical_restarts.py, S4: 1 of 45 attestations in a VM while drivers still loaded). A result, met or not, is never asked for again.
        self.retried = None
        for attempt in (1, 2):
            if attempt == 2:
                time.sleep(RETRY_WAIT)                   # module loads come in bursts
            p = sh("tgos", "attest", "--verifier", self.verifier, "--verifier-key", self.pubkey, "--allow-insecure-http", "--json")
            self.save(f"{name}.json" if attempt == 1 else f"{name}-again.json", p.stdout)
            try:
                return json.loads(p.stdout)
            except ValueError:
                self.save(f"{name}{'' if attempt == 1 else '-again'}.stderr.txt", p.stderr)
                why = f"tgos attest gave no result (exit {p.returncode}): {p.stderr.strip()[-300:] or 'nothing on stderr'}"
                self.retried = why
        raise RuntimeError(f"{why}; also on a second try")

    def tamper(self, scenario: str, *args) -> dict:
        """One scenario of the suite's malicious agent; returns its log."""
        p = sh(sys.executable, "-B", GUEST / "tamper_agent.py", scenario, "--verifier", self.verifier, "--out", self.raw, *args)
        if scenario in ("export-keys", "activate"):
            return json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else {"harness_error": p.stderr[-600:]}
        f = self.raw / f"{scenario}.json"
        return json.loads(f.read_text()) if p.returncode == 0 and f.exists() else {"harness_error": f"exit {p.returncode}: {p.stderr[-600:]}", "steps": []}

    def own_state(self) -> None:
        """`tgos attest` replaces the saved result of the last attestation, and a signing key that the TPM does not load is renamed: the tests work on a copy (agent.py reads TGOS_STATE)."""
        state = self.raw / "state"; state.mkdir()
        for f in ("ak.pub", "ak.priv"):
            if (Path("/var/lib/tgos") / f).exists():
                shutil.copy(Path("/var/lib/tgos") / f, state / f)
        os.environ["TGOS_STATE"] = str(state)


def write_summary(out: Path, what: str, notes: str, tgos: str, started: str, results: list[dict]) -> int:
    """OUT/summary.json and OUT/summary.txt; returns how many tests failed."""
    failed = sum(r["outcome"] != "PASS" for r in results); passed = len(results) - failed
    head = {"what": what, "notes": notes, "tgos": tgos, "kernel": os.uname().release, "started": started, "ended": now(), "passed": passed, "failed": failed}
    (out / "summary.json").write_text(json.dumps({**head, "tests": results}, indent=1) + "\n")
    (out / "summary.txt").write_text("\n".join([f"# {what}", f"# {notes}", f"# TGOS {tgos}, kernel {head['kernel']}, {started} to {head['ended']}: {passed} passed, {failed} failed"] + [
        f"\n{r['outcome']}  {r['id']}  {r['attack']}\n      expected: {r['expected']}" + "".join(f"\n      {x}" for x in (r["problems"] or r["caught_by"])) for r in results]) + "\n")
    print(f"{passed} passed, {failed} failed; {out}/summary.txt", flush=True)
    return failed


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def view(doc: dict) -> dict:
    """The suite's short form of a local status or a signed result: verdict, statuses, failing_all and others."""
    from tests.system.securitysuite.cases import summarize
    return summarize(doc)


def judge(pc: Pc, res: dict, refused=(), not_met=None, tpm: int = 0) -> tuple[list[str], list[str], list]:
    """`refused`: for each submission, words of the reason with which the verifier must refuse it (HTTP 400). Without it the one submission must be answered not_met, with a
    valid signature, and `not_met` names the checks that must fail and words of their reason. `tpm`: how many steps the TPM must refuse. A step that was not made is a failure."""
    from tgos.verifier.service import verify_result_signature
    steps, probs, caught, seen = res.get("steps") or [], [], [], []
    if res.get("harness_error"):
        probs.append("not executed: " + res["harness_error"])
    probs += [f"the agent stopped: {s.get('error')}" for s in steps if s["step"] == "exception"]
    probs += [f"{s['step']}: HTTP {s['http_status']}, so this part of the attack was not made" for s in steps if s["step"].endswith("create session") and s["http_status"] != 200]
    subs = [s for s in steps if s.get("http_status") is not None and not s["step"].endswith("create session")]
    if len(subs) != (len(refused) or 1):
        probs.append(f"{len(subs)} of {len(refused) or 1} submissions were made")
    for s, words in zip(subs, refused or (None,)):
        state, fails = (s.get("verdict") or {}).get("state"), s.get("failing_checks") or []
        seen.append({"step": s["step"], "http": s["http_status"], "verdict": state, "failing": fails})
        if words and s["http_status"] == 400:
            why = (s.get("response") or {}).get("error") or ""
            (caught if words in why else probs).append(f"verifier refused: {why}")
        elif not words and s["http_status"] == 200 and state == "not_met":
            detail = {c["id"]: c["detail"] for c in s["response"]["result"]["checks"]}
            caught.append("not_met: " + ", ".join(fails))
            for c, reason in (not_met or {}).items():
                (caught if c in fails and reason in detail.get(c, "") else probs).append(f"{c} {'failed' if c in fails else 'did NOT fail'}: {detail.get(c, '')[:300]}")
            if not verify_result_signature(s["response"], pc.pubkey):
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
            caught.append(f"TPM refused: {s['step']} ({why.group(0)})")
        else:
            probs.append(f"{s['step']}: failed, but not because the TPM refused: {(s.get('stderr') or '')[-200:]}")
    if len(asked) != tpm:
        probs.append(f"the TPM was asked {len(asked)} times, not {tpm}")
    return probs, caught, seen


# --- the tests ------------------------------------------------------------------------------------------------------
def n08a(pc: Pc) -> None:
    import enforce_probe as ep
    from tests.system.securitysuite.cases import REFUSAL_ERRNOS, protected_refusal_problems
    ours = [m for m in ("dummy", "eummy", "tgos_suite_unsigned", "tgos_suite_rogue") if not Path(f"/sys/module/{m}").exists()]     # one that is loaded already is the owner's
    with tempfile.TemporaryDirectory(prefix="tgos-physical-") as tmp:
        t = Path(tmp); mod = t / "mod"
        sh("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=TGOS suite rogue key", "-keyout", t / "k.pem", "-out", t / "c.pem", check=True)
        built = sh("bash", GUEST / "build-test-modules.sh", env={"OUT": str(mod), "ROGUE_KEY": str(t / "k.pem"), "ROGUE_CERT": str(t / "c.pem"), "REBUILD": "1"}, check=True).stdout
        # a module of this kernel with its genuine signature, and one letter of a name in it changed
        src, changed = Path(f"/lib/modules/{os.uname().release}/kernel/drivers/net/dummy.ko"), mod / "dummy_changed.ko"
        if src.exists():
            data = bytearray(src.read_bytes()); data[data.index(b"dummy")] ^= 1; changed.write_bytes(data)
        script = t / "enforce_probe.py"; shutil.copy(GUEST / "enforce_probe.py", script)
        for f in (t, mod, script):                       # the probe starts itself again as the two users, who must be able to read it
            f.chmod(0o755)
        p = sh(sys.executable, "-B", script, "probe", "--module", mod / "tgos_suite_unsigned.ko", "--rogue-module", mod / "tgos_suite_rogue.ko", "--users", ",".join(pc.two_users))
        rep = json.loads(p.stdout)
        rep["probes"].append(ep.probe_module("module-changed", str(changed), "signed, then changed"))
    for m in ours:                                       # only if the kernel took one
        if Path(f"/sys/module/{m}").exists():
            sh("rmmod", m)
    pc.save("enforcement-probe.json", rep)
    probes = {x["id"]: x for x in rep["probes"]}
    probs, notes, caught = protected_refusal_problems(rep)
    x = probes["module-changed"]
    if x["outcome"] == "refused" and x["errno"] in REFUSAL_ERRNOS:
        caught.insert(2, f"kernel refused module-changed: {x['errno']}")
    else:
        probs.append(f"module-changed: {x['outcome']} {x['errno']} ({x['detail']})")
    probs += [f"{i}: refused with {probes[i]['errno']}, not by the signature check" for i in ("module-unsigned", "module-rogue-signed", "module-changed")
              if probes.get(i, {}).get("outcome") == "refused" and probes[i]["errno"] not in ("EKEYREJECTED", "EBADMSG")]
    if probes.get("ptrace-root", {}).get("outcome") == "allowed":
        notes.append("ptrace-root: allowed and not counted: at ptrace_scope 1 root may attach to a user's process")
    probs += [f"{i}: not executed ({x.get('detail')})" for i, x in probes.items() if x["outcome"] == "skipped" and i != "module-changed"]
    add("N-08a", "Root tries to load three kernel modules (one without a signature, one signed with a self-made key, one of the kernel's own with one letter changed), to write to /dev/mem and to a "
        "CPU register (MSR), to get access to the I/O ports, and to load a kernel with kexec (both system calls). An ordinary user tries to attach to a process of its own that it did not start and "
        "to another user's process, and to load a BPF program and a BPF map",
        "the kernel refuses each of these. Not counted, because Protected Gaming Mode allows it (ptrace_scope 1): a user attaches to its own child process, root attaches to a user's process", probs, caught + notes, {"modules": built.replace(str(mod) + "/", "").strip().splitlines(), "lockdown": rep["context"].get("lockdown"),
                                                             "ptrace_scope": rep["context"].get("ptrace_scope"), "probes": {i: [x["outcome"], x.get("errno")] for i, x in probes.items()}})


def p03(pc: Pc) -> None:
    from tgos.evidence import unb64
    from tgos.tpm import credential as cred, structures as st
    keys = pc.tamper("export-keys")
    ek, ak = st.parse_public(unb64(keys["ek_public"])), st.parse_public(unb64(keys["ak_public"]))
    other_ek = st.parse_public((VEC / "ek.pub").read_bytes())
    secret, wrong = os.urandom(32), ak.name[:2] + bytes(b ^ 0xFF for b in ak.name[2:])
    probs, caught, seen = [], [], {}
    for name, (to, sec, key_name, good) in {"this TPM and this key": (ek, secret, ak.name, True), "this TPM, another key": (ek, os.urandom(32), wrong, False),
                                            "another TPM": (other_ek, os.urandom(32), ak.name, False)}.items():
        f = pc.raw / f"cred-{len(seen)}.blob"; f.write_bytes(cred.tpm2_tools_credential_file(*cred.make_credential(to, sec, key_name)))
        res = pc.tamper("activate", "--cred", f)
        why = re.search(r"Esys_ActivateCredential\(\w+\) - (tpm:(?!warn)[^\n]*)", res.get("error") or "")
        seen[name] = "opened" if res.get("ok") else "refused" if why else "not tried"
        if res.get("ok") and good and res.get("secret") == sec.hex():
            caught.append("the TPM opens the credential made for it and its key")
        elif why and not good:
            caught.append(f"TPM refused the credential for {name} ({why.group(1)})")
        else:
            probs.append(f"credential for {name}: {seen[name]}{'' if res.get('ok') else f': {res}'}")
    add("P-03", "Two encrypted secrets (TPM credentials) that this TPM must not open: one made for a signing key that it does not hold, one made for another TPM (the software TPM of a lab VM). For comparison, one made for this TPM and its key",
        "the TPM opens only the one that was made for it and its key", probs, caught, seen)


def tpm_clock(doc: dict, audit: Path) -> int | None:
    """The TPM's clock (milliseconds) in the quote of one `tgos attest --json` answer, or None. Since E-382 (D-184) a signed result no longer carries it: the
    verifier's audit log keeps it for its operator (here: this run's verifier, which read it from a quote whose signature it checked), and the agent keeps its own
    quote's next to the result, unsigned. A verifier before E-382 has it in the signed result's quote.clock."""
    result = doc.get("result") or {}
    sid = result.get("session_id")
    try:
        lines = audit.read_text().splitlines()
    except OSError:
        lines = []
    clocks = []
    for line in reversed(lines):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and rec.get("event") == "appraised" and rec.get("session") == sid:
            clocks.append((rec.get("quote_clock") or {}).get("clock"))
            break
    clocks += [((result.get("quote") or {}).get("clock") or {}).get("clock"), (doc.get("quote_clock") or {}).get("clock")]
    return next((c for c in clocks if isinstance(c, int) and not isinstance(c, bool)), None)


def p04(pc: Pc) -> None:
    probs, caught, clocks = [], [], []
    for i in (1, 2):
        d = pc.attest(f"fresh-{i}"); v = view(d)
        clocks.append((v.get("session_id"), tpm_clock(d, pc.state / "audit.jsonl"), v["verdict"]))
        time.sleep(1)
    if any(c[2] != "met" for c in clocks):
        probs.append(f"the fresh attestations were {[c[2] for c in clocks]}, not met")
    elif clocks[0][0] == clocks[1][0] or None in (clocks[0][1], clocks[1][1]) or not clocks[1][1] > clocks[0][1]:
        probs.append(f"the session repeats, or the TPM's clock cannot be read or does not go on ({clocks[0][1]}, {clocks[1][1]})")
    else:
        caught.append("two fresh attestations: met, different sessions, the TPM's clock goes on")
    pc.tamper("prepare-session", "--save", pc.raw / "late-evidence.json"); t0 = time.monotonic()
    time.sleep(125)
    late = pc.tamper("submit", "--body", pc.raw / "late-evidence.json")
    p, c, seen = judge(pc, late, refused=("expired or already used session",))
    add("P-04", "Genuine evidence that is handed in 125 seconds after it was prepared. For comparison, two attestations in time",
        "the late evidence is refused, because a session lives for 120 seconds; the two in time are met", probs + p, caught + c, {"late": seen, "seconds": round(time.monotonic() - t0)})


def n09a(pc: Pc) -> None:
    honest = pc.tamper("honest")
    ok = [s for s in honest.get("steps", []) if (s.get("verdict") or {}).get("state") == "met"]
    p, c, seen = judge(pc, pc.tamper("replay", "--replay", pc.raw / "evidence-honest.json"),
                       refused=("already used session", "evidence is for a different session", "nonce (extraData) mismatch"))
    if not ok:
        p.insert(0, f"the same agent without an attack was not met ({honest.get('harness_error') or [s.get('verdict') for s in honest.get('steps', [])]}): the refusals would say nothing")
    else:
        c.insert(0, "the same agent without an attack: met")
    add("N-09ap", "Genuine evidence that the verifier has already accepted is sent again: to its own session, to a new session, and to a new session with that session's number written into it",
        "the verifier refuses all three: the session is used up, the evidence names another session, the quote is an old one", p, c, seen)


def protected_line() -> str:
    return " ".join(w for w in Path("/proc/cmdline").read_text().split() if not w.startswith("BOOT_IMAGE="))


def n09bc(pc: Pc) -> None:
    line = protected_line() + " tgos.suite=forged"
    for tid, scen, must, what, expected in (("N-09bp", "eventlog-data", {"MB-2": "event data contradicts digests"}, "A word is added to the kernel command line in the boot log that the PC sends. The log's checksums stay as they were; what the PC reports about itself is changed to match",
                                   "not met: MB-2 fails, because the text does not fit its checksum; the checks K-1 to K-4, which rest on that log, fail with it"),
                                  ("N-09cp", "eventlog-data-digest", {"MB-1": "PCR digest in quote does not match", "TPM-1": "quote ok=False"}, "The same change, with the checksums calculated anew so that they fit",
                                   "not met: MB-1 and TPM-1 fail, because the log no longer gives the values that the TPM signed")):
        p, c, seen = judge(pc, pc.tamper(scen, "--cmdline", line), not_met=must)
        add(tid, what, expected, p, c, seen)


def n09d(pc: Pc) -> None:
    p, c, seen = judge(pc, pc.tamper("foreign-ak", "--ak-pub", VEC / "ak.pub", "--ak-priv", VEC / "ak.priv"),
                       refused=("signature does not verify with the attestation key", "evidence keys differ"), tpm=2)
    add("N-09d", "A session opened with the signing key of another TPM (the software TPM of a lab VM)",
        "this PC's TPM refuses to load that key and to open the session's secret; the verifier refuses both quotes that are signed with this PC's own key instead", p, c, seen)


def n09e(pc: Pc) -> None:
    p, c, seen = judge(pc, pc.tamper("foreign-ek", "--ek-pub", VEC / "ek.pub", "--ek-cert", VEC / "ek-rsa-cert.der"), refused=("nonce (extraData) mismatch",), tpm=1)
    add("N-09e", "A session opened with the endorsement key and certificate of another TPM (the software TPM of a lab VM)",
        "this PC's TPM cannot open the session's secret, and the verifier refuses the quote that is sent without it", p, c, seen)


def n09f(pc: Pc) -> None:
    p, c, seen = judge(pc, pc.tamper("reduced-pcrs", "--pcrs", "0,1,2,3,4,5,6,7"), not_met={"MB-1": "quote does not cover required PCRs", "TPM-1": "quote ok=False"})
    add("N-09f", "A correctly signed quote over the TPM registers 0 to 7 only. Missing are, among others, 8 (kernel command line), 9 (files that GRUB loaded), 10 (the kernel's own measurements) and 14 (enrolled keys)",
        "not met: MB-1 and TPM-1 fail, because registers that the verifier needs (8, 9 and 14) are missing", p, c, seen)


def n09h(pc: Pc) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from tgos.verifier import service
    good = pc.attest("to-forge"); edited = copy.deepcopy(good)
    edited["result"]["issued_at"] += 86400; edited["result"]["expires_at"] += 86400
    resigned = copy.deepcopy(edited); k = Ed25519PrivateKey.generate()
    resigned["signature"] = base64.b64encode(k.sign(service.canonical(resigned["result"]))).decode()
    resigned["verifier_public_key"] = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    rc, probs, caught = {}, [], []
    for name, doc in (("genuine", good), ("edited", edited), ("edited and signed with another key", resigned)):
        rc[name] = sh("tgos", "verify-result", pc.save(f"forged-{len(rc)}.json", doc), "--public-key", pc.pubkey).returncode
        if rc[name] != (0 if name == "genuine" else 1):           # 1 = refused, 2 = the file could not be read
            probs.append(f"tgos verify-result: {name}: exit code {rc[name]}")
        else:
            caught.append(f"tgos verify-result: {name}: {'accepted' if rc[name] == 0 else 'refused'}")
    add("N-09h", "The verifier's signed result (met, valid for 10 minutes) is made valid for one more day; then the changed result is signed with another key",
        "tgos verify-result, given the verifier's public key, accepts the genuine result and refuses both changed ones", probs, caught, rc)


def n10(pc: Pc) -> None:
    real = Path("/sys/firmware/efi/mok-variables/MokListRT").read_bytes()
    lists, pos = [], 0
    while pos + 28 <= len(real):
        size = struct.unpack_from("<I", real, pos + 16)[0]
        if size < 28:
            break
        lists.append(real[pos:pos + size]); pos += size
    f = pc.raw / "MokListRT-shorter"; f.write_bytes(b"".join(lists[:-1]) or b"\0" * 28)
    p, c, seen = judge(pc, pc.tamper("mok-substitute", "--mok", f), not_met={"SB-3": "status: mismatch"})
    add("N-10p", f"The list of enrolled keys (MokListRT) that the PC sends lacks the last of its {len(lists)} parts" if len(lists) > 1 else "The PC sends an empty list of enrolled keys (MokListRT)",
        "not met: SB-3 fails, because this is not the list that was measured into TPM register 14 at the start", p, c, seen)
    p, c, seen = judge(pc, pc.tamper("mok-omit"), not_met={"SB-3": "status: missing"})
    add("N-10p2", "The list of enrolled keys (MokListRT) is left out", "not met: SB-3 fails, because the list that was measured into TPM register 14 at the start is missing", p, c, seen)


def sysctl(pc: Pc) -> None:
    key = "kernel.dmesg_restrict"
    was = sh("sysctl", "-n", key, check=True).stdout.strip()
    try:
        sh("sysctl", "-w", f"{key}=0", check=True); d = pc.status(); pc.save("status-sysctl-changed.json", d)
    finally:
        held = {s: signal.signal(s, signal.SIG_IGN) for s in STOP_SIGNALS}       # nothing may interrupt the repair
        try:
            sh("systemctl", "restart", "tgos-protected-sysctl.service")
            now = sh("sysctl", "-n", key).stdout.strip()
            if now != was:
                sh("sysctl", "-w", f"{key}={was}")
        finally:
            for s, h in held.items():
                signal.signal(s, h)
    changed, back, probs = view(d), view(pc.status()), []
    if changed["verdict"] != "not_met" or changed["statuses"].get("PM-2") != "fail" or changed["statuses"].get("K-9") != "warn":
        probs.append(f"changed: {changed['verdict']}, PM-2 {changed['statuses'].get('PM-2')}, K-9 {changed['statuses'].get('K-9')}")
    if now != was or back["verdict"] != "met":
        probs.append(f"afterwards: {key}={now} (was {was}), {back['verdict']} {back.get('failing_all')}")
    add("SYSCTL", f"Root sets {key} to 0 while the PC runs. The kernel allows that; the test is whether it is noticed",
        "the next local check (tgos status) is not met: PM-2 fails, K-9 warns. After a restart of tgos-protected-sysctl.service the value is back and the PC is met", probs,
        [] if probs else ["PM-2 fails and K-9 warns while it is changed", f"afterwards {key}={now} and met"], {"failing": changed["failing_all"]})


TRACES = "N-08a"                                                   # leaves traces until the next restart: only if --only names it
TESTS = {"P-03": p03, "P-04": p04, "N-09a": n09a, "N-09bc": n09bc, "N-09d": n09d, "N-09e": n09e, "N-09f": n09f, "N-09h": n09h, "N-10": n10, "SYSCTL": sysctl, TRACES: n08a}


def running(pattern: str) -> list[str]:
    """Names of running programs that fit the pattern."""
    names = set()
    for p in Path("/proc").glob("[0-9]*/comm"):
        try:
            names.add(p.read_text().strip())
        except OSError:                                  # it has ended in the meantime
            pass
    return sorted(n for n in names if re.match(pattern, n, re.I))


def pc_state() -> dict:
    """What must be the same after the tests: the kernel's taint value and the TPM's counter, keys and NV indices."""
    tpm = {x: sh("tpm2_getcap", x, env={"TPM2TOOLS_TCTI": "device:/dev/tpmrm0"}, check=True).stdout for x in ("properties-variable", "handles-persistent", "handles-nv-index")}
    return {"tainted": Path("/proc/sys/kernel/tainted").read_text().strip(),
            "lockout_counter": re.search(r"TPM2_PT_LOCKOUT_COUNTER: (\S+)", tpm["properties-variable"]).group(1), "in_lockout": re.search(r"inLockout:\s+(\S+)", tpm["properties-variable"]).group(1),
            "stored_keys": sorted(re.findall(r"0x[0-9A-Fa-f]+", tpm["handles-persistent"])), "nv_indices": sorted(re.findall(r"0x[0-9A-Fa-f]+", tpm["handles-nv-index"]))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--out", required=True, type=Path); ap.add_argument("--only", default="")
    a = ap.parse_args(); only = [x for x in a.only.split(",") if x]
    if os.geteuid() or not os.environ.get("SUDO_USER") or os.environ["SUDO_USER"] == "root":
        ap.error("run this with sudo, as a normal user")
    if sh("systemd-detect-virt").stdout.strip() != "none":
        ap.error("this is a virtual machine: use lab/suite/run-suite.sh")
    for u in ("nobody", os.environ["SUDO_USER"]):
        try:
            grp.getgrnam(u)
        except KeyError:
            ap.error(f"there is no group {u}: the ptrace tests need a group with the user's name")
    if bad := [x for x in only if x not in TESTS]:
        ap.error(f"unknown test {bad}; there are {', '.join(TESTS)}")
    if games := running(r"wineserver|gamescope|BEService|EasyAntiCheat|start_protected|EpicGames" + ("|steam" if TRACES in only else "")):
        ap.error(f"close every game first{' and Steam' if TRACES in only else ''} (running: {', '.join(games)})")
    os.umask(0o077); pc = Pc(a.out.resolve())
    if not pc.out.exists():
        if not pc.out.parent.is_dir():
            ap.error(f"{pc.out.parent} does not exist")
        pc.out.mkdir(); pc.out.chmod(0o755); os.chown(pc.out, pc.user.pw_uid, pc.user.pw_gid)
    if pc.raw.exists():
        ap.error(f"{pc.raw} exists: choose another folder")
    pc.raw.mkdir()
    before, t0 = view(pc.status()), pc_state()
    if before["verdict"] != "met":
        ap.error(f"this PC is {before['verdict']} (failing: {before.get('failing_all')}); the tests need a PC that is met")
    pc.own_state()
    for s in STOP_SIGNALS[1:]:                           # a closed terminal or a kill: run the finally blocks all the same
        signal.signal(s, lambda n, _f: sys.exit(f"stopped by signal {n}"))
    started = now()
    try:
        pc.start_verifier()
        for name, fn in TESTS.items():
            if name in only or not only and name != TRACES:
                try:
                    fn(pc)
                except Exception as e:  # noqa: BLE001 - one broken test must not hide the others, and it counts as a failure
                    add(name, "(the test itself broke)", "", [f"{type(e).__name__}: {e}"], [])
    finally:
        pc.stop_verifier()
    after, t1 = view(pc.status())["verdict"], pc_state()
    same = all(t0[k] == t1[k] for k in ("tainted", "stored_keys", "nv_indices")) and int(t1["lockout_counter"], 0) <= int(t0["lockout_counter"], 0)
    t0, t1 = ({k: len(x) if isinstance(x, list) else x for k, x in t.items()} for t in (t0, t1))         # numbers only: the summary is published
    probs = [] if after == "met" and same and t1["in_lockout"] == "0" else [f"{after}; {t0} -> {t1}"]
    add("AFTER", "The PC after all tests", "met; the kernel's taint value and the TPM's stored keys and NV indices are the same as before, its lockout counter is not higher", probs, [] if probs else ["met", f"before {t0}, after {t1}"])
    failed = write_summary(pc.out, "Attacks of the TGOS security suite that need no restart, repeated on a real PC (PHYSICAL) with lab/suite/physical.py",
                     "A letter p: the suite does this test in another boot (General mode, or with a foreign key enrolled); here it was done in Protected Gaming Mode. SYSCTL and AFTER are not in the suite. "
                     "Its P-01 and P-02 (the PC is met, locally and for the verifier) are checked at the start and in P-04. The verifier ran on this PC too and accepts physical TPMs only. "
                     "Not done: N-11 (a device taken out of its IOMMU group), N-12 (a virtual TPM) and every test that needs a restart."
                     + ("" if TRACES in only else " N-08a (foreign kernel modules, /dev/mem, kexec and others) leaves traces until the next restart and waits for one."),
                     sh("tgos", "--version").stdout.strip(), started, RESULTS)
    for f in ("summary.json", "summary.txt"):
        os.chown(pc.out / f, pc.user.pw_uid, pc.user.pw_gid)
    print("Restart the PC before you start a game: until then its list of measured files names the refused modules." if TRACES in only else f"Not run: {TRACES} (see --help)" if not only else "")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
