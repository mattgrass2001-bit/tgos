"""KI-69 / E-104: mutate the real `tgos status` captures in tests/fixtures at random paths with odd values that strict
JSON allows, read each one as the dashboard reads a file, and build the dashboard model; print every place that raised.
Run from the repository's root:  python3 evidence/fixes/dashboard-strict/fuzz.py SEED CASES [TOP-KEYS] [resign]
TOP-KEYS (comma-separated) limits the changes to those parts of the status; "resign" signs a changed result again with a
throwaway key that is pinned, so that the model reads the deep parts of a signed result too."""
import copy, json, random, sys, traceback
from pathlib import Path
sys.path.insert(0, "src")
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.dashboard.sources import pick_attestation, parse_json_object
FIX = Path("tests/fixtures")
caps = [json.loads(p.read_text()) for p in sorted(FIX.glob("s*.json"))]
ODD = [None, True, False, 0, -1, 1e308, -1e308, 2**80, 10**400, -(10**400), "", "x", "\u00e9\ufffd", [], {}, [1, "a"], {"a": 1}, "AAAA", "nan"]
def paths(doc, pre=()):
    yield pre
    if isinstance(doc, dict):
        for k, v in doc.items():
            yield from paths(v, pre + (k,))
    elif isinstance(doc, list):
        for i, v in enumerate(doc):
            yield from paths(v, pre + (i,))
def setp(doc, p, val):
    if not p:
        return val
    d = doc
    for k in p[:-1]:
        d = d[k]
    d[p[-1]] = val
    return doc
import base64
from cryptography.hazmat.primitives import serialization as _ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as _Ed
from tgos.verifier.service import canonical
KEY = _Ed.generate()
PUB = base64.b64encode(KEY.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw)).decode()
def resign(att):
    if isinstance(att, dict) and isinstance(att.get("result"), dict):
        try:
            att["signature"] = base64.b64encode(KEY.sign(canonical(att["result"]))).decode()
            att["verifier_public_key"] = PUB
        except Exception:
            pass
rng = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
seen = {}
n = 0
for cap in caps:
    ps = list(paths(cap))
    if len(sys.argv) > 3:
        ps = [p for p in ps if p[:1] and p[0] in sys.argv[3].split(",")] or ps
    for _ in range(int(sys.argv[2]) if len(sys.argv) > 2 else 400):
        doc = copy.deepcopy(cap)
        for _ in range(rng.choice([1, 1, 2, 3])):
            p = rng.choice(ps)
            try:
                doc = setp(doc, p, copy.deepcopy(rng.choice(ODD)))
            except (KeyError, IndexError, TypeError):
                pass
        n += 1
        try:
            raw = json.dumps(doc, allow_nan=False).encode()
            st = parse_json_object(raw)
        except ValueError:
            continue
        if len(sys.argv) > 4:
            resign(st.get("last_attestation"))
        for cfg in (AttestationConfig(present=True, verifier_public_key=PUB), AttestationConfig(present=True, verifier_public_key=cap.get("last_attestation", {}).get("verifier_public_key") if isinstance(cap.get("last_attestation"), dict) else None), AttestationConfig(present=False)):
            try:
                latest = copy.deepcopy(st.get("last_attestation")) if rng.random() < 0.5 else None
                if isinstance(latest, dict) and isinstance(latest.get("result"), dict):
                    latest["result"]["issued_at"] = rng.choice(ODD + [9e99])
                    resign(latest)
                att, src = pick_attestation(st, latest if isinstance(latest, dict) else None)
                m = build_model(Inputs(status=st, status_source="helper", attestation=att, attestation_path=src, config=cfg, now=1796300000.0))
                json.dumps(m.to_dict())
            except Exception as exc:
                tb = traceback.extract_tb(exc.__traceback__)[-1]
                key = (type(exc).__name__, tb.filename.split("/")[-1], tb.lineno)
                seen.setdefault(key, (str(exc)[:120], p))
print(n, "cases")
for k, v in sorted(seen.items()):
    print(k, v)
