"""Planted faults for E-218: each fault removes one guard in a copy of src/, and tests/test_fuzz_regression.py runs on
that copy. A fault counts as caught when at least one fuzz test fails. A fault marked
[masked: ...] removes a guard that an earlier check makes unreachable; it is expected to pass, and the reason says why. The faults are the kind of regression the fuzz
tests exist for: a bounds check, a type check on attester JSON, an exception kept inside the verifier, a signature or
digest check.

Run from the repository's root: python3 evidence/fixes/parser-fuzz/planted-faults.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FAULTS = [
    ("F0 control (no change)", "", [("", "")]),
    ("F1 TPM structures: the Reader's bounds check removed", "tgos/tpm/structures.py",
     [("if n < 0 or self.pos + n > len(self.data):", "if n < 0:")]),
    ("F2 event log: a bounds check and the struct.error safety net removed", "tgos/eventlog/tcg.py",
     [("except (struct.error, IndexError) as exc:  # defence", "except IndexError as exc:  # defence"),
      ("        if p + 4 > len(raw):\n            raise EventLogError(f\"event at offset {pos}: eventSize truncated\")",
       "        if False:\n            raise EventLogError(f\"event at offset {pos}: eventSize truncated\")")]),
    ("F3 signature lists: the SignatureSize check removed", "tgos/eventlog/uefi.py",
     [("pos + list_size > len(raw) or sig_size < 16:", "pos + list_size > len(raw):")]),
    ("F4 IMA list: a bounds check removed", "tgos/eventlog/ima.py",
     [("    if size < 0 or pos + size > len(raw):\n        raise ImaLogError(f\"{what} at offset {pos} exceeds",
       "    if size < 0:\n        raise ImaLogError(f\"{what} at offset {pos} exceeds")]),
    ("F5 IMA list: the template digest check removed", "tgos/eventlog/ima.py",
     [("if not entry.violation and hashlib.sha1(hash_input, usedforsecurity=False).digest() != digest:",
       "if False:")]),
    ("F6 policy: the attester's lsm list taken as given", "tgos/policy/checks.py",
     [("lsms = [str(x) for x in rt.lsm] if isinstance(rt.lsm, (list, tuple)) else []", "lsms = [str(x) for x in rt.lsm]")]),
    ("F7 verifier: the attester's /proc/cmdline taken as text", "tgos/verifier/service.py",
     [("if not isinstance(proc, str) or not proc.strip():", "if not proc.strip():")]),
    ("F8 quote: the AK's RSA signature not checked", "tgos/tpm/quote.py",
     [("key.verify(sig.rsa_sig, message, padding.PKCS1v15(), h)", "pass")]),
    ("F9 verifier: a malformed evidence body's TypeError not kept inside [masked: Evidence.from_dict type-checks "
     "every field and raises only ValueError, so this clause is defence in depth that no input reaches]",
     "tgos/verifier/service.py",
     [("except (ValueError, KeyError, TypeError) as exc:\n            raise VerifierError(f\"malformed evidence",
       "except (ValueError, KeyError) as exc:\n            raise VerifierError(f\"malformed evidence")]),
    ("F10 EK certificate: an unreadable extension list raises out of the check", "tgos/tpm/ekcert.py",
     [("    except ValueError as exc:   # the leaf is not signed-checked yet", "    except KeyError as exc:   # the leaf is not signed-checked yet")]),
    # E-219: the relying party's side, `tgos verify-result`
    ("F11 verify-result: the Ed25519 signature not checked", "tgos/verifier/service.py",
     [('        pub.verify(strict_b64decode(signed["signature"]), canonical(signed["result"]))', "        pass")]),
    ("F12 verify-result: the embedded key not compared with the pinned one", "tgos/verifier/service.py",
     [("            if not hmac.compare_digest(embedded, want):", "            if False:")]),
    ("F13 strict JSON: a key twice accepted (the last value wins)", "tgos/evidence.py",
     [("object_pairs_hook=_one_value_per_key, parse_float", "parse_float")]),
    ("F14 strict base64: another spelling of the same bytes accepted", "tgos/evidence.py",
     [("    if n:\n        last = text[-4:]", "    if False:\n        last = text[-4:]")]),
    ("F15 strict JSON: nesting too deep raises RecursionError", "tgos/evidence.py",
     [("    except RecursionError:\n        raise ValueError(\"JSON document is nested too deeply\")",
       "    except KeyError:\n        raise ValueError(\"JSON document is nested too deeply\")")]),
    ("F16 verify-result: an empty --challenge or --expect-* skipped (the bug review RF-1 of E-219 found)", "tgos/cli.py",
     [("            if value is not None and not value.strip():", "            if False:")]),
    ("F17 verify-result: an expired result counts as current", "tgos/verifier/service.py",
     [("    if now > expires:", "    if False:")]),
    ("F18 verify-result: a result without a valid lifetime passes", "tgos/cli.py",
     [('    elif lifetime != "valid":', '    elif False:')]),
]
TEST = "tests/test_fuzz_regression.py"

caught = 0
for name, rel, edits in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT / "src", Path(tmp) / "src")
        os.symlink(ROOT / "data", Path(tmp) / "data")
        if rel:
            f = Path(tmp) / "src" / rel
            text = f.read_text()
            for old, new in edits:
                assert text.count(old) == 1, f"{name}: the text to change is not unique ({text.count(old)}): {old[:60]}"
                text = text.replace(old, new)
            f.write_text(text)
        env = dict(os.environ, PYTHONPATH=str(Path(tmp) / "src"), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TEST], cwd=ROOT, env=env,
                           capture_output=True, text=True)
        failing = sorted(set(re.findall(r"^FAILED tests/test_fuzz_regression\.py::(\S+)", r.stdout, re.M)))
        summary = re.sub(r" in [0-9.]+s.*", "", (r.stdout.strip().splitlines() or ["(no output)"])[-1])
        masked = "[masked:" in name
        ok = (r.returncode == 0) if not rel or masked else (r.returncode != 0)
        caught += bool(rel) and not masked and r.returncode != 0
        print(f"{name}: {summary} -> {'ok' if ok else ('CAUGHT, so not masked' if masked else 'NOT CAUGHT')}")
        for t in failing:
            print(f"    {t}")
n_masked = sum("[masked:" in f[0] for f in FAULTS)
print(f"caught {caught} of {len(FAULTS) - 1 - n_masked} faults; {n_masked} guard(s) masked by an earlier check, as expected")
