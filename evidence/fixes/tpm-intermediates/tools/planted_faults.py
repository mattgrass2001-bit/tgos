"""Planted faults for tools/tpm_roots.py add-intermediate (E-232). Each mutant must make the tests fail."""
import shutil, subprocess, sys, os
from pathlib import Path
REPO = Path(sys.argv[1])
TOOL = (REPO / "tools" / "tpm_roots.py").read_text()
M = [
 ("fingerprint not compared", 'if hashlib.sha256(der).hexdigest() != want:', 'if False:'),
 ("fingerprint format not checked", 'if not re.fullmatch(r"[0-9a-f]{64}", want):', 'if False:'),
 ("self-issued allowed", 'if cert.subject == cert.issuer:\n        raise Refused("self-issued', 'if False:\n        raise Refused("self-issued'),
 ("DICE allowed", 'if ekcert._strict_dice(cert):', 'if False:'),
 ("issuer problems ignored", '    if problems:\n        raise Refused("the verifier', '    if False:\n        raise Refused("the verifier'),
 ("duplicate hash allowed", 'if e["sha256"] == digest or e["sha256"] == hashlib.sha256(der).hexdigest():', 'if False:'),
 ("duplicate key allowed", '        if _spki(other) == key:\n            raise Refused(f"already stored as {e[\'file\']} (same public key)")\n    for e in index', '        if False:\n            raise Refused(f"already stored as {e[\'file\']} (same public key)")\n    for e in index'),
 ("anchor hash not checked", 'if hashlib.sha256(path.read_bytes()).hexdigest() != e["sha256"]:\n                continue\n            store', 'if False:\n                continue\n            store'),
 ("anchor signature not checked", 'if any(a.issues(cert) for a in store.anchors):', 'if store.anchors:'),
 ("intermediate kind accepted as issuer", '        if e["kind"] != "physical":\n            continue\n        path = data', '        if False:\n            continue\n        path = data'),
 ("vendor not checked", 'if not re.fullmatch(r"[a-z0-9_-]+", vendor):\n        raise Refused(f"bad vendor name {vendor!r}")\n    if not re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", fetched):\n        raise Refused("--fetched must be YYYY-MM-DD")\n    index = _index(data)\n    _cert', 'if False:\n        raise Refused(f"bad vendor name {vendor!r}")\n    if not re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", fetched):\n        raise Refused("--fetched must be YYYY-MM-DD")\n    index = _index(data)\n    _cert'),
 ("existing file overwritten", '    out = data / "intermediates" / vendor / name\n    if out.exists():', '    out = data / "intermediates" / vendor / name\n    if False:'),
 ("name not sanitized", 'name = re.sub(r"[^A-Za-z0-9._()-]+", "_", name or "intermediate")', 'name = name or "intermediate"'),
 ("listed_sha256 not recorded", 'entry["source"]["listed_sha256"] = sha256.replace(":", "").lower()', 'pass'),
 ("save_supplementary saves anchors only", 'return save_anchors(data, ("physical", "intermediates"))', 'return save_anchors(data)'),
 ("restore order not sorted", 'for e, raw in sorted(saved, key=lambda s: s[0]["kind"] != "physical"):', 'for e, raw in saved:'),
 ("restore drops fingerprint", 'src.get("listed_sha256", "")', '""'),
 ("restore adds intermediates as anchors", '            if e["kind"] == "physical":\n                add_anchor', '            if True:\n                add_anchor'),
 ("import uses save_anchors", 'saved, lost = save_supplementary(DATA)', 'saved, lost = save_anchors(DATA)'),
 ("save_anchors default includes intermediates", 'kinds: tuple[str, ...] = ("physical",)', 'kinds: tuple[str, ...] = ("physical", "intermediates")'),
]
tests = ["tests/test_tpm_intermediates_supplementary.py", "tests/test_tpm_roots_supplementary.py"]
caught = 0
for name, old, new in M:
    n = TOOL.count(old)
    if n != 1:
        print(f"SKIP (pattern x{n}): {name}"); continue
    work = Path("/tmp/mut-inter"); shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(REPO, work, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    (work / "tools" / "tpm_roots.py").write_text(TOOL.replace(old, new))
    env = dict(os.environ, PYTHONPATH=str(work / "src"), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests], cwd=work, env=env,
                       capture_output=True, text=True)
    ok = r.returncode != 0
    caught += ok
    first = next((l for l in r.stdout.splitlines() if l.startswith("FAILED")), "")
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[:110]}")
print(f"{caught} of {len(M)} caught")
