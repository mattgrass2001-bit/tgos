"""Fetch the intermediates TGOS lacks from the vendor URLs listed in tpm-ca-certificates' .tpm-intermediates.yaml and
check each against the SHA-256 fingerprint listed there. Usage: fetch_inters.py YAML OUTDIR NAME..."""
import hashlib, json, subprocess, sys
from pathlib import Path
import yaml
doc = yaml.safe_load(Path(sys.argv[1]).read_text())
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
want = set(sys.argv[3:])
res = []
for v in doc["vendors"]:
    for c in v["certificates"]:
        if c["name"] not in want:
            continue
        fp = c["validation"]["fingerprint"]["sha256"].replace(":", "").lower()
        f = out / (c["uri"].rsplit("/", 1)[-1])
        r = subprocess.run(["curl", "-sS", "-m", "30", "-o", str(f), "-w", "%{http_code}", c["uri"]], capture_output=True, text=True)
        raw = f.read_bytes() if f.exists() else b""
        res.append({"vendor": v["id"], "name": c["name"], "uri": c["uri"], "http": r.stdout, "file": f.name,
                    "sha256_file": hashlib.sha256(raw).hexdigest(), "sha256_listed": fp})
print(json.dumps(res, indent=1))
