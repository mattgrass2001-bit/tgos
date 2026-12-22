"""Every TCG measurement log in tests/vectors and evidence/: its dbx from PCR 7 compared with Microsoft's list (sbcerts.read_dbx)."""
import collections, os, struct, sys
sys.path.insert(0, "src")     # run from the repository root
from tgos.eventlog import tcg
from tgos.status import sbcerts as S
res = collections.Counter(); n = 0
for base in ("tests/vectors", "evidence"):
    for dp, dn, fn in os.walk(base):
        for f in fn:
            p = os.path.join(dp, f)
            if os.path.getsize(p) > 4_000_000:
                continue
            try:
                raw = open(p, "rb").read()
                if b"Spec ID Event03" not in raw[:200]:
                    continue
                log = tcg.parse(raw)
            except Exception:
                continue
            n += 1
            var = {}
            for e in log.events:
                if e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and len(e.data) >= 32:
                    chars, size = struct.unpack_from("<QQ", e.data, 16)
                    var[e.data[32:32 + 2 * chars].decode("utf-16-le", "replace")] = e.data[32 + 2 * chars:32 + 2 * chars + size]
            if "dbx" not in var:
                res["no dbx event"] += 1; continue
            m, opt, rev, other, err = S.read_dbx(var["dbx"])
            res[f"missing {sum(m.values())}, optional {opt}, revoked {rev}, other {other}, error {err!r}"] += 1
print(f"{n} logs"); [print(f"  {v}: {k}") for k, v in sorted(res.items())]
