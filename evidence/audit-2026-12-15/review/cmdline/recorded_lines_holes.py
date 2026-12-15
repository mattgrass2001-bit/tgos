"""Holes in evidence/audit-2026-12-15/fixes/recorded_lines.py: lines it does not collect.
(1) TCG event logs stored base64 inside JSON evidence (only decoded here); (2) lines in tests/*.py (skipped there).
For (1): runs old (e091fe0) and new K-6 on every line not already collected and prints differences. Lines are not printed."""
import base64, binascii, hashlib, importlib.util, json, re, sys
from pathlib import Path
ROOT = Path(".")
sys.argv = ["x", str(ROOT)]
spec = importlib.util.spec_from_file_location("rl", ROOT / "evidence/audit-2026-12-15/fixes/recorded_lines.py")
rl = importlib.util.module_from_spec(spec); sys.modules["rl"] = rl; spec.loader.exec_module(rl)
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    rl.main()
known = set(rl.lines)
from tgos.eventlog import tcg
from tgos.policy import measured, cmdline as new
spec = importlib.util.spec_from_file_location("cmdline_old", "evidence/audit-2026-12-15/review/cmdline/old/cmdline_old.py")
old = importlib.util.module_from_spec(spec); sys.modules["cmdline_old"] = old; spec.loader.exec_module(old)

extra = {}
def strings(v):
    if isinstance(v, dict):
        for x in v.values(): yield from strings(x)
    elif isinstance(v, list):
        for x in v: yield from strings(x)
    elif isinstance(v, str) and len(v) > 200 and re.fullmatch(r"[A-Za-z0-9+/=\s]+", v):
        yield v
for path in sorted((ROOT / "evidence").rglob("*.json")) + sorted((ROOT / "tests").rglob("*.json")):
    try:
        data = json.loads(path.read_bytes())
    except Exception:
        continue
    for s in strings(data):
        try:
            raw = base64.b64decode(s)
            log = tcg.parse(raw)
            mb = measured.interpret(log)
        except Exception:
            continue
        if mb.kernel_cmdline is not None:
            extra.setdefault(mb.kernel_cmdline.data, str(path.relative_to(ROOT)))
new_lines = {l: w for l, w in extra.items() if l not in known}
print(f"recorded_lines.py collects {len(known)} lines; base64 event logs in JSON hold {len(extra)} lines, "
      f"{len(new_lines)} of them not collected")
for l, w in new_lines.items():
    a, b = old.k6_findings(old.parse(l)), new.k6_findings(new.parse(l))
    print(f"  {hashlib.sha256(l).hexdigest()[:12]} first={w} same_findings={(a.gating, a.advisory) == (b.gating, b.advisory)} "
          f"gating={len(b.gating)}")
py = [p for p in (ROOT / "tests").rglob("*.py") if b"BOOT_IMAGE" in p.read_bytes() or b"kernel_cmdline" in p.read_bytes()]
print(f"tests/*.py files that mention BOOT_IMAGE or kernel_cmdline (skipped by recorded_lines.py): {len(py)}")
