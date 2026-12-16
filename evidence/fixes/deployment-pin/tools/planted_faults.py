"""Planted faults for E-240 (K-11): copy src/, tools/ and tests/ to a temp dir (data/, evidence/, lab/ and image/ linked),
apply one fault, run the K-11 tests there. A fault is caught when the run fails (or hangs past the time limit).
Usage: python3 planted_faults.py REPO [FAULT-NAME-PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
DP = "src/tgos/policy/deployment.py"
SL = "src/tgos/eventlog/systemd_log.py"
CH = "src/tgos/policy/checks.py"
SV = "src/tgos/verifier/service.py"
AG = "src/tgos/agent/agent.py"
CO = "src/tgos/status/collectors.py"
MO = "src/tgos/dashboard/model.py"
TESTS = ["tests/test_deployment_pin.py", "tests/test_boot_files.py"]
FAULTS = [
    ("replay not checked: every record counts", DP, "        if value == pcr11:\n            bound = i + 1\n            break\n",
     "        bound = i + 1\n"),
    ("a record's word not checked against its digest", DP,
     "hashlib.sha256(r.string.encode(\"utf-8\")).hexdigest() == r.sha256\n        except",
     "True\n        except"),
    ("anything may follow leave-initrd", DP, "    if tuple(rest) != AFTER[:len(rest)]:", "    if False:"),
    ("ready twice accepted", DP, "    if tuple(rest) != AFTER[:len(rest)]:",
     "    if not set(rest) <= set(AFTER):"),
    ("composefs without fs-verity accepted", DP, "    if f.mode != \"composefs-verity\":", "    if False:"),
    ("a withdrawal ignored", DP, "    if withdrawn:\n", "    if False:\n"),
    ("an unlisted digest accepted", DP, "    if not named:\n", "    if False:\n"),
    ("emergency word not named", DP, "    if EMERGENCY in words:\n", "    if False:\n"),
    ("first word not checked", DP, "    if words[0] != ENTER:\n", "    if False:\n"),
    ("log error ignored", DP, "    if log.error is not None:\n", "    if False:\n"),
    ("shown() does not clean control characters", DP, "    text = \"\".join(c if \" \" <= c <= \"~\" else \"?\" for c in word[:SHOWN])",
     "    text = word[:SHOWN]"),
    ("the list next to the shim allowlist ignored", DP, "        if sibling.exists():\n            base = sibling\n",
     "        pass\n"),
    ("installed deployments' lists ignored", DP, "            if q.is_file():\n", "            if False:\n"),
    ("K-11 without K-10", CH,
     "    matched = (k10.evidence.get(\"matched\") or {}) if k10 is not None and k10.status == PASS else None",
     "    matched = (k10.evidence.get(\"matched\") or {}) if k10 is not None else None"),
    ("an initrd not shown to measure accepted (RV40-1)", CH,
     "    elif matched.get(\"pins_deployment\") is not True:\n", "    elif False:\n"),
    ("K-11 without K-6 (RV40-2)", CH, "    if k6 is None or k6.status not in (PASS, WARN):\n", "    if False:\n"),
    ("boot-files.json: any pins_deployment value", "src/tgos/policy/bootfiles.py",
     "    if not isinstance(pins, bool):\n", "    if False:\n"),
    ("K-10 evidence without the flag", CH, "                               \"pins_deployment\": e.pins_deployment}",
     "                               }"),
    ("a lone surrogate raises (RV40-5)", DP,
     "        try:\n            plain = r.string is not None and hashlib.sha256(r.string.encode(\"utf-8\")).hexdigest() == r.sha256\n"
     "        except UnicodeEncodeError:       # a lone surrogate: strict_json_loads keeps them out, this is the backstop (RV40-5)\n"
     "            plain = False\n",
     "        plain = r.string is not None and hashlib.sha256(r.string.encode(\"utf-8\")).hexdigest() == r.sha256\n"),
    ("K-11 without systemd.tpm2_measured_os", CH, "    if not measured_os_on(cmd):\n", "    if False:\n"),
    ("measured_os: any value is on", CH,
     "    return bool(values) and all(v is None or v.lower() in SYSTEMD_TRUE for v in values)",
     "    return bool(values)"),
    ("measured_os: only the last value read", CH,
     "    return bool(values) and all(v is None or v.lower() in SYSTEMD_TRUE for v in values)",
     "    return bool(values) and (values[-1] is None or values[-1].lower() in SYSTEMD_TRUE)"),
    ("local: every problem is unknown", CH,
     "    status = UNKNOWN if (ctx.mode == \"local\" and finding is not None and finding.unlisted and len(problems) == 1) else FAIL",
     "    status = UNKNOWN if ctx.mode == \"local\" else FAIL"),
    ("remote: an unlisted digest is unknown too", CH,
     "    status = UNKNOWN if (ctx.mode == \"local\" and finding is not None and finding.unlisted and len(problems) == 1) else FAIL",
     "    status = UNKNOWN if (finding is not None and finding.unlisted and len(problems) == 1) else FAIL"),
    ("K-11 counted in the verdict", CH, "VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + (\"K-6\", \"PM-2\", \"K-10\")",
     "VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + (\"K-6\", \"PM-2\", \"K-10\", \"K-11\")"),
    ("K-11 applies to every boot", CH, "    if mb is None or cmd is None or not cmd.protected:\n        return Check(\"K-11\"",
     "    if mb is None or cmd is None:\n        return Check(\"K-11\""),
    ("verifier: PCR 11 taken without the quote covering it", SV,
     "    if not covered or not isinstance(value, bytes) or len(value) != 32:",
     "    if not isinstance(value, bytes) or len(value) != 32:"),
    ("verifier: PCR 11 taken from an unverified quote", SV,
     "    if not qv.ok or qv.attest is None:\n        return None, \"the quote did not verify\"\n",
     "    if qv.attest is None:\n        return None, \"the quote did not verify\"\n"),
    ("reader keeps every PCR", SL, "        if type(pcr) is not int or pcr != PCR:", "        if pcr is None:"),
    ("reader takes true for 1... and 11.0", SL, "        if type(pcr) is not int or pcr != PCR:",
     "        if pcr != PCR:"),
    ("reader follows a symbolic link", SL, "os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC",
     "os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC"),
    ("reader reads a FIFO", SL, "        if not stat.S_ISREG(st.st_mode):\n            return Pcr11Log(error=\"unreadable\")\n", ""),
    ("reader ignores the sticky bit", SL, "incomplete=bool(st.st_mode & stat.S_ISVTX)", "incomplete=False"),
    ("reader has no size limit (both checks gone)", SL,
     "            if size > MAX_LOG_BYTES:\n                return Pcr11Log(error=\"too-large\")\n", ""),
    ("reader keeps any number of records", SL, "        if len(out) == MAX_RECORDS:\n", "        if False:\n"),
    ("evidence: extra keys in a record pass", SL, "            if not isinstance(r, dict) or set(r) - {\"sha256\", \"string\"}:",
     "            if not isinstance(r, dict):"),
    ("evidence: no limit on records", SL, "        if len(records) > MAX_RECORDS:\n", "        if False:\n"),
    ("evidence: upper-case or short digests pass", SL,
     "            if digest is not None and not (isinstance(digest, str) and _HEX64.fullmatch(digest)):",
     "            if digest is not None and not isinstance(digest, str):"),
    ("agent reads the log before the quote", AG,
     "        msg, sig, pcrs = quote(w, nonce)\n        ima_log = read_ima_log()  # right after the quote (review eventlog-1/policy-2: IMA boot_aggregate seal)\n        pcr11_log = systemd_log.read()",
     "        pcr11_log = systemd_log.read()\n        msg, sig, pcrs = quote(w, nonce)\n        ima_log = read_ima_log()  # right after the quote (review eventlog-1/policy-2: IMA boot_aggregate seal)\n        "),
    ("agent sends no log", AG, "                      pcr11_log=pcr11_log)", "                      pcr11_log=None)"),
    ("tgos status reads the log before the PCRs", CO,
     "    out.pcrs = read_pcrs_sysfs(\"sha256\")\n    # K-11 (D-121): PCR 11 as the TPM holds it, then systemd's log, which only grows (read after the PCR).\n    from ..eventlog import systemd_log\n",
     "    from ..eventlog import systemd_log\n    _early = systemd_log.read()\n    out.pcrs = read_pcrs_sysfs(\"sha256\")\n"),
    ("dashboard: K-11 among the counted kernel checks", MO,
     "(\"K-1\", \"K-2\", \"K-3\", \"K-4\", \"K-5\", \"K-6\", \"K-10\")),", "(\"K-1\", \"K-2\", \"K-3\", \"K-4\", \"K-5\", \"K-6\", \"K-10\", \"K-11\")),"),
]
ONLY = sys.argv[2:]          # optional: names (or beginnings of names) of the faults to plant
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests"):
            shutil.copytree(REPO / d, t / d)
        for d in ("data", "evidence", "lab", "image"):
            os.symlink(REPO / d, t / d)
        f = t / rel
        text = f.read_text()
        if text.count(old) != 1:
            print(f"STALE  {name}: pattern found {text.count(old)} times", flush=True); continue
        f.write_text(text.replace(old, new))
        if name.startswith("reader has no size limit"):
            f.write_text(f.read_text().replace(
                "        if st.st_size > MAX_LOG_BYTES:\n            return Pcr11Log(error=\"too-large\")\n", ""))
        if name == "dashboard: K-11 among the counted kernel checks":
            f.write_text(f.read_text().replace("\"CPU-1\", \"K-11\")),", "\"CPU-1\")),"))
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
                               cwd=t, env=env, capture_output=True, text=True, timeout=180)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (hung past 180 s)"
        caught += ok
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""), flush=True)
print(f"{caught} of {len(FAULTS)} caught")
