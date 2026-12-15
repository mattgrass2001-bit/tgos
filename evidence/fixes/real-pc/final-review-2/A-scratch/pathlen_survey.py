"""Survey: pathLenConstraint, EKU, keyUsage, validity of every stored Intel intermediate and anchor (review A)."""
import sys, datetime as dt
from pathlib import Path
sys.path.insert(0, "/tmp/review-A/src")
from tgos.tpm import ekcert as ek

root = Path("/tmp/review-A/data/tpm-roots")
store = ek.TrustStore()
store.add_dir(root / "physical", "physical")
store.add_dir(root / "intermediates", "physical", as_intermediate=True)
print("anchors", len(store.anchors), "strict intermediates", len(store.intermediates),
      "lenient usable", len(store.usable_lenient()), "skipped", len(store.skipped))
for s in store.skipped:
    print("  SKIPPED", s[:200])
vendor = sys.argv[1] if len(sys.argv) > 1 else "ODCA"
for c in store.intermediates:
    name = c.subject.rfc4514_string()
    if vendor.lower() not in name.lower():
        continue
    exts = ek._extension_map(c.tbs_certificate_bytes)
    ca, pl, ku, unk = ek._ca_constraints(exts)
    eku = ek._eku(exts[ek.OID_EXTENDED_KEY_USAGE][1]) if ek.OID_EXTENDED_KEY_USAGE in exts else None
    print(f"{name[:70]:70s} <- {c.issuer.rfc4514_string()[:45]:45s} pathLen={pl} eku={eku} until={c.not_valid_after_utc:%Y-%m-%d}")
for li in store.lenient_intermediates:
    if vendor.lower() in li.subject.lower():
        print("LENIENT", li.subject[:70], "pathLen", li.path_length, "eku", li.eku, "until", li.not_after.date(), "verified", bool(li.verified_by))
