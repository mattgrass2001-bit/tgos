"""Planted faults for E-380 (D-182, TGOS-PRIV-1): each fault lets `tgos attest` link the results of two verifiers through
one AK, lose a verifier's AK, or keep the keys where others can read them, and must make tests/test_ak_per_verifier.py
fail. A fault is one or more edits; each text to change must occur once in its file. Run from the repository's root:
python3 evidence/privacy/e380/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
AGENT, EVIDENCE = "src/tgos/agent/agent.py", "src/tgos/evidence.py"
FAULTS = [
    ("attest uses the shared AK", [(AGENT, "prepare_keys(w, ak_home(verifier))", "prepare_keys(w)")]),
    ("prepare_keys ignores its home", [(AGENT, "    home = STATE if home is None else home\n", "    home = STATE\n")]),
    ("one AK per host, not per verifier", [(AGENT, "return f\"{scheme}://{_host_identity(u.hostname or '')}:{port}{_path_identity(u.path)}\"",
                                             "return f\"{_host_identity(u.hostname or '')}\"")]),
    ("the path not part of the verifier", [(AGENT, "{port}{_path_identity(u.path)}\"", "{port}\"")]),
    ("the port not part of the verifier", [(AGENT, ":{port}{_path_identity", "{_path_identity")]),
    # Dropping .lower() in _host_identity changes nothing: urlsplit's hostname is in lower case already. The case of the
    # host is planted where the host is read: "user info makes a new AK" reads the host from netloc as written.
    ("a final dot makes a new AK", [(AGENT, "    host = host.lower().rstrip(\".\")", "    host = host.lower()")]),
    ("an IPv6 address in another spelling makes a new AK", [(AGENT, "        ip = ipaddress.ip_address(host)\n", "        ip = ipaddress.ip_address(host + \"!\")\n")]),
    ("a name outside ASCII not written in IDNA", [(AGENT, "            host = host.encode(\"idna\").decode(\"ascii\")", "            pass")]),
    ("no default port", [(AGENT, "    port = u.port or {\"https\": 443, \"http\": 80}.get(scheme, 0)", "    port = u.port or 0")]),
    ("a trailing slash makes a new AK", [(AGENT, "    return \"/\".join(out).rstrip(\"/\")", "    return \"/\".join(out)")]),
    ("escapes of unreserved characters not decoded", [(AGENT, "        return c if c in _UNRESERVED else \"%\" + m[1].upper()", "        return m[0]")]),
    ("an escaped slash decoded", [(AGENT, "        return c if c in _UNRESERVED else \"%\" + m[1].upper()", "        return c")]),
    ("dot segments kept", [(AGENT, "        if seg == \".\":\n            continue\n", "")]),
    ("user info makes a new AK", [(AGENT, "{_host_identity(u.hostname or '')}", "{_host_identity(u.netloc.rsplit(':', 1)[0] if u.port else u.netloc)}")]),
    ("the directory named after the verifier", [(AGENT, "    return STATE / \"aks\" / digest[:32]",
                                                  "    return STATE / \"aks\" / verifier_identity(verifier).replace(\"/\", \"_\")")]),
    ("parents made with the umask's mode", [(AGENT, "            d.mkdir(exist_ok=True, mode=0o700)\n            os.chmod(d, 0o700)",
                                              "            d.mkdir(exist_ok=True)")]),
    ("a loose aks/ left loose", [(AGENT, "            os.chmod(d, 0o700)", "            pass")]),
    ("the state directory made private", [(AGENT, "        if STATE in d.parents:\n            d.mkdir", "        if d == STATE or STATE in d.parents:\n            d.mkdir")]),
    ("no lock around the AK", [(AGENT, "        fcntl.flock(lock, fcntl.LOCK_EX)\n", "")]),
    ("an unloadable AK replaced in the shared place", [(AGENT, "    akpub, akpriv = home / \"ak.pub\", home / \"ak.priv\"",
                                                         "    akpub, akpriv = home / \"ak.pub\", home / \"ak.priv\"\n    if home != STATE and not akpub.exists():\n        akpub, akpriv = STATE / \"ak.pub\", STATE / \"ak.priv\"")]),
    ("the shared AK moved into the first verifier's place", [(AGENT, "    _private_dir(home)\n",
                                                               "    _private_dir(home)\n    if home != STATE and (STATE / \"ak.pub\").exists():\n        (STATE / \"ak.pub\").rename(home / \"ak.pub\")\n        (STATE / \"ak.priv\").rename(home / \"ak.priv\")\n")]),
    ("a bad port reaches the TPM", [(EVIDENCE, "        u.port                      # a port that is no number or out of range is refused here (E-380)\n", "")]),
    ("a query reaches the TPM", [(EVIDENCE, "    if u.query or u.fragment or \"?\" in (url or \"\") or \"#\" in (url or \"\"):", "    if False:")]),
    ("an empty query allowed", [(EVIDENCE, "    if u.query or u.fragment or \"?\" in (url or \"\") or \"#\" in (url or \"\"):", "    if u.query or u.fragment:")]),
    ("a host that IDNA refuses raises", [(AGENT, "    identity = verifier_identity(verifier).encode(\"utf-8\", \"backslashreplace\")", "    identity = verifier_identity(verifier).encode()")]),
]
TESTS = ["tests/test_ak_per_verifier.py"]
caught = 0
for name, edits in FAULTS:
    originals = {}
    try:
        for rel, old, new in edits:
            path = ROOT / rel
            text = originals.setdefault(path, path.read_text()) if path not in originals else path.read_text()
            assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
            path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
