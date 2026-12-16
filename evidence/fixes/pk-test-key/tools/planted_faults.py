"""Planted faults for E-235: copy src/ to a temp dir, apply one fault, run tests/test_pk_test_key.py against it."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
M = "tgos/policy/measured.py"
C = "tgos/policy/checks.py"
D = "tgos/dashboard/model.py"
FAULTS = [
    ("no PK read at all", M, "                    mb.pk_test_key, mb.pk_unread = pk_test_key(v.data)\n", "                    pass\n"),
    ("hash list ignored", M, "            if sha1 in PK_TEST_KEY_SHA1:", "            if False:"),
    ("only DO NOT TRUST", M, 'PK_TEST_KEY_WORDS = ("DO NOT TRUST", "DO NOT SHIP")', 'PK_TEST_KEY_WORDS = ("DO NOT TRUST",)'),
    ("case-sensitive", M, 'upper = "".join(ch.upper() if ch.isascii() else "?" for ch in text)', "upper = text"),
    ("Unicode case rules", M, 'upper = "".join(ch.upper() if ch.isascii() else "?" for ch in text)', "upper = text.upper()"),
    ("control characters shown", M, 'shown = "".join(ch if ch.isprintable() else "?" for ch in text)', "shown = text"),
    ("raw bytes shown", M, "                    if where == \"bytes\":\n", "                    if False:\n"),
    ("duplicate PK before the separator read", M, "            if v.name in seen_config:\n", "            if v.name in seen_config and v.name == \"PK\":\n                mb.pk_test_key, mb.pk_unread = pk_test_key(v.data)\n            if v.name in seen_config:\n"),
    ("subject only", M, '(("subject", cert.subject.rfc4514_string()), ("issuer", cert.issuer.rfc4514_string()))', '(("subject", cert.subject.rfc4514_string()),)'),
    ("no raw fallback", M, '                names = (("bytes", entry.data.decode("latin-1")),)', '                names = ()'),
    ("first entry only", M, "            n += 1\n", "            n += 1\n            if n > 1:\n                break\n"),
    ("hash only on x509", M, "            sha1 = hashlib.sha1(entry.data).hexdigest()\n            if sha1 in PK_TEST_KEY_SHA1:", "            sha1 = hashlib.sha1(entry.data).hexdigest()\n            if sl.type == 'x509' and sha1 in PK_TEST_KEY_SHA1:"),
    ("unreadable PK crashes", M, "    except uefi.UEFIParseError as e:\n        return", "    except KeyError as e:\n        return"),
    ("too-many counted as unread silently", M, '        return "", f"it holds more than', '        return "", ""  # f"it holds more than'),
    ("no entry limit", M, "lists = uefi.parse_signature_lists(data, PK_MAX_ENTRIES)", "lists = uefi.parse_signature_lists(data)"),
    ("finding not cut", M, 'return cut(f"entry {n}\'s {where} contains \'{word}\': {shown}", PK_TEXT_LIMIT), ""', 'return f"entry {n}\'s {where} contains \'{word}\': {shown}", ""'),
    ("FAIL instead of WARN", C, "st = (WARN if mb.pk_test_key else PASS) if ok else FAIL", "st = (FAIL if mb.pk_test_key else PASS) if ok else FAIL"),
    ("WARN on unread PK", C, "st = (WARN if mb.pk_test_key else PASS) if ok else FAIL", "st = (WARN if (mb.pk_test_key or mb.pk_unread) else PASS) if ok else FAIL"),
    ("WARN hides FAIL", C, "st = (WARN if mb.pk_test_key else PASS) if ok else FAIL", "st = WARN if mb.pk_test_key else (PASS if ok else FAIL)"),
    ("no detail", C, ' + pk_note,', ','),
    ("no remediation", C, '{PASS: "", WARN: REMEDIATION["pk_test_key"]}', '{PASS: "", WARN: ""}'),
    ("no evidence", C, '{"platform_key": {"test_key": mb.pk_test_key, "not_read": mb.pk_unread}}', '{}'),
    ("dashboard line missing", D, '      "warn": "Enabled, but the platform key is a known test key (PKfail)"}),', '      }),'),
    ("last PK event read", M, '''            if separators.get(7):
                mb.anomalies.append(f"#{ev.index}: PCR 7 configuration event '{v.name}' after the PCR 7 separator (post-boot injection?)")''', '''            if separators.get(7) and v.name == "PK":
                mb.pk_test_key, mb.pk_unread = pk_test_key(v.data)
            if separators.get(7):
                mb.anomalies.append(f"#{ev.index}: PCR 7 configuration event '{v.name}' after the PCR 7 separator (post-boot injection?)")'''),
]
caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        shutil.copytree(REPO / "src", src)
        os.symlink(REPO / "data", Path(tmp) / "data")
        f = src / rel
        text = f.read_text()
        if text.count(old) != 1:
            print(f"STALE  {name}: pattern found {text.count(old)} times"); continue
        f.write_text(text.replace(old, new))
        env = dict(os.environ, PYTHONPATH=str(src), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(REPO / "tests/test_pk_test_key.py")],
                           cwd=REPO, env=env, capture_output=True, text=True, timeout=600)
        ok = r.returncode != 0
        caught += ok
        last = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""))
print(f"{caught} of {len(FAULTS)} caught")
