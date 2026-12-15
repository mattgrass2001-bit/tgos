"""Survey: notAfter of every stored intermediate and anchor in data/tpm-roots (read-only).
Run from the review tree: PYTHONPATH=src python3 -I evidence/audit-2026-12-15/review/ekcert/expiry_survey.py <repo>"""
import sys, collections, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
from tgos.tpm import ekcert
roots = Path(sys.argv[1]) / "data" / "tpm-roots"
NOW = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc)
rows = []
for kind in ("physical", "intermediates"):
    for p in sorted((roots / kind).glob("**/*")):
        if not p.is_file() or p.suffix.lower() not in (".pem", ".crt", ".cer", ".der"):
            continue
        data = p.read_bytes()
        try:
            ders = [c for c in ekcert.load_pem_certificates(data)] if b"-----BEGIN" in data else [ekcert.load_certificate(data)]
            for c in ders:
                rows.append((c.not_valid_after_utc, kind, p.relative_to(roots).as_posix(), c.not_valid_before_utc))
        except ValueError:
            try:
                li = ekcert.parse_lenient_intermediate(data, p.name)
                rows.append((li.not_after, kind + "(lenient)", p.relative_to(roots).as_posix(), li.not_before))
            except Exception as e:
                a = ekcert._lenient_anchor(data, "physical", p.name)
                rows.append((a.not_after, kind + "(lenient-anchor)", p.relative_to(roots).as_posix(), a.not_before))
rows.sort()
by_year = collections.Counter()
for na, kind, rel, nb in rows:
    if kind.startswith("intermediates") and na.year <= 2036:
        print(f"{na:%Y-%m-%d}  {kind:22s} {rel}  (from {nb:%Y-%m-%d})")
    if kind.startswith("intermediates"):
        by_year["expired" if na < NOW else ("<=2030" if na.year <= 2030 else ("<=2035" if na.year <= 2035 else ">2035"))] += 1
print("intermediates by notAfter:", dict(by_year))
