"""Single-fix mutants for the verifier fixes of the audit of 2026-12-15 (TPM-1/VER-1, TPM-2/VER-2, TPM-3, VER-3, VER-4,
VER-5) and of the second round after the independent review (RV-1 to RV-3, RE-5, Evidence.from_json). Each mutant
undoes ONE part of the fix in a copy of src/ and runs tests/test_audit_verifier.py against it; a mutant is caught when
at least one test fails. The first round's output is verifier-mutants.txt (23 mutants, on 7b6fa2d); the second round's
is verifier-mutants-review.txt. For the second round the VER-3 mutant names the new decoder (strict_b64decode).

Run from the repository root:  python3 evidence/audit-2026-12-15/fixes/verifier_mutants.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

MUTANTS = {
    "TPM-1 parser: count limit back to 16": [
        ("src/tgos/tpm/structures.py", "if count > len(HASH_ALGS):", "if count > 16:")],
    "TPM-1 parser: repeated bank allowed": [
        ("src/tgos/tpm/structures.py", "        if alg in seen:\n", "        if False:\n")],
    "TPM-1 parser: sizeofSelect up to 8 again": [
        ("src/tgos/tpm/structures.py", "if size > PCR_SELECT_MAX:", "if size > 8:")],
    "TPM-1 _admit: no bank check": [
        ("src/tgos/verifier/service.py", "derive_nonce(sid, sess.secret, sess.challenge), usable_banks=PCR_BANKS)",
         "derive_nonce(sid, sess.secret, sess.challenge))")],
    "TPM-1 bind: whole selection hashed per prefix": [
        ("src/tgos/verifier/service.py",
         "bound = quote.first_matching_pcr_value(att, pcr_values, sig.hash_alg, \"sha256\", imamod.IMA_PCR, prefixes)",
         "bound = next((k for k, v in enumerate(prefixes) if hmac.compare_digest(quote.expected_pcr_digest(att, "
         "{**pcr_values, 'sha256': {**pcr_values['sha256'], imamod.IMA_PCR: v}}, sig.hash_alg), att.pcr_digest)), None)")],
    "TPM-2 pseudonym over the request's bytes": [
        ("src/tgos/verifier/service.py", "return hmac.new(self.pseudonym_key, EK_PSEUDONYM_LABEL + spki, hashlib.sha256)",
         "return hmac.new(self.pseudonym_key, ek if isinstance(ek, (bytes, bytearray)) else area.raw, hashlib.sha256)")],
    "TPM-2 pseudonym without the label": [
        ("src/tgos/verifier/service.py", "EK_PSEUDONYM_LABEL + spki", "spki")],
    "TPM-3 parser: any hash algorithm": [
        ("src/tgos/tpm/structures.py", "        if alg not in HASH_ALGS:\n", "        if False:\n")],
    "TPM-3 verify_quote: coverage step raises": [
        ("src/tgos/tpm/quote.py", "        except TPMParseError as exc:\n            return res.fail(f\"quote selects a PCR bank",
         "        except KeyError as exc:\n            return res.fail(f\"quote selects a PCR bank")],
    "TPM-3 verify_quote: digest step raises": [
        ("src/tgos/tpm/quote.py", "        except (KeyError, TPMParseError) as exc:\n            return res.fail(str(exc))",
         "        except KeyError as exc:\n            return res.fail(str(exc))")],
    "VER-3 duplicate keys accepted": [
        ("src/tgos/evidence.py", "        if key in out:\n            raise", "        if False:\n            raise")],
    "VER-3 lenient base64 signature": [
        ("src/tgos/verifier/service.py", 'strict_b64decode(signed["signature"])', 'base64.b64decode(signed["signature"])')],
    "VER-3 verify-result does not print the verdict": [
        ("src/tgos/cli.py", '+ f"; {lifetime_text}; {_signed_verdict(r)}")', '+ f"; {lifetime_text}")')],
    "VER-4 RecursionError escapes strict_json_loads": [
        ("src/tgos/evidence.py", "    except RecursionError:\n        raise ValueError",
         "    except KeyboardInterrupt:\n        raise ValueError")],
    "VER-4 old result shape check": [
        ("src/tgos/agent/agent.py", "ok = (text(verdict[\"state\"]) and text(verdict[\"note\"])",
         "ok = (text(verdict[\"state\"]) and True"),
        ("src/tgos/agent/agent.py", "and isinstance(verdict[\"failing\"], list) and all(text(f) for f in verdict[\"failing\"])",
         "and True"),
        ("src/tgos/agent/agent.py", "all(text(c.get(k)) for k in", "all(k in c for k in"),
        ("src/tgos/agent/agent.py", "and text(result[\"verifier\"][\"name\"]) and text(result[\"verifier\"][\"mode\"])",
         "and isinstance(result[\"verifier\"], dict)"),
        ("src/tgos/agent/agent.py", "and text(result[\"platform\"][\"tpm_trust\"])", "and isinstance(result[\"platform\"], dict)")],
    "VER-4 tpm2-tools timeout escapes": [
        ("src/tgos/agent/agent.py", "    except subprocess.TimeoutExpired:   #", "    except KeyboardInterrupt:   #")],
    "VER-4 tpm2_quote YAML error escapes": [
        ("src/tgos/agent/agent.py", "    except (yaml.YAMLError, UnicodeDecodeError) as exc:\n        raise AgentError(f\"tpm2_quote",
         "    except KeyboardInterrupt as exc:\n        raise AgentError(f\"tpm2_quote")],
    "VER-4 NV index list YAML error escapes": [
        ("src/tgos/agent/agent.py", "except (AgentError, yaml.YAMLError, UnicodeDecodeError):", "except AgentError:")],
    "VER-4 no catch-all in cmd_attest": [
        ("src/tgos/cli.py", "    except Exception as exc:  # noqa: BLE001 - a traceback would exit 1",
         "    except KeyboardInterrupt as exc:  # noqa: BLE001 - a traceback would exit 1")],
    "VER-5 parse_float accepts infinity": [
        ("src/tgos/evidence.py", "    if not math.isfinite(value):", "    if False:")],
    "VER-5 canonical allows NaN/Infinity": [
        ("src/tgos/verifier/service.py", 'separators=(",", ":"), allow_nan=False)', 'separators=(",", ":"))')],
    "VER-5 _send allows NaN/Infinity": [
        ("src/tgos/verifier/service.py", "data = json.dumps(obj, allow_nan=False).encode()", "data = json.dumps(obj).encode()")],
    "VER-5 evidence serialised after the session is used": [
        ("src/tgos/verifier/service.py", "            raise VerifierError(f\"evidence is not standard JSON: {exc} (session left open)\") from None\n"
         "        self._consume(sid, sess)\n",
         "            raise VerifierError(f\"evidence is not standard JSON: {exc} (session left open)\") from None\n"),
        ("src/tgos/verifier/service.py", "        ev = self._admit(sid, sess, body)\n",
         "        ev = self._admit(sid, sess, body)\n        self._consume(sid, sess)\n")],
    # --- second round (review RV-1 to RV-3, RE-5, Evidence.from_json) ---
    "RV-1/RV-2 strict_json_loads lets unpaired surrogates through": [
        ("src/tgos/evidence.py", "    refuse_unpaired_surrogates(doc)\n    return doc", "    return doc")],
    "RV-2 the surrogate walk skips keys": [
        ("src/tgos/evidence.py", "            stack.extend(item)\n            stack.extend(item.values())",
         "            stack.extend(item.values())")],
    "RV-2 the surrogate walk skips arrays": [
        ("src/tgos/evidence.py", "        elif isinstance(item, (list, tuple)):\n            stack.extend(item)",
         "        elif isinstance(item, (list, tuple)):\n            pass")],
    "RV-2 canonical lets unpaired surrogates through": [
        ("src/tgos/verifier/service.py", "    refuse_unpaired_surrogates(obj)\n    return json.dumps(",
         "    return json.dumps(")],
    "RV-1 cli prints with strict errors again": [
        ("src/tgos/cli.py", "    _print_without_encoding_errors()\n    p = argparse", "    p = argparse")],
    "RV-3 strict_b64decode checks the alphabet only": [
        ("src/tgos/evidence.py", "        if base64.b64encode(raw[3 * (n // 4 - 1):]) != ",
         "        if False and base64.b64encode(raw[3 * (n // 4 - 1):]) != ")],
    "RV-3 the embedded verifier key read leniently": [
        ("src/tgos/verifier/service.py", 'embedded = strict_b64decode(signed["verifier_public_key"])',
         'embedded = base64.b64decode(signed["verifier_public_key"], validate=True)')],
    "RV-3 the pinned key read leniently by verify_result_signature": [
        ("src/tgos/verifier/service.py", "else strict_b64decode(expected_public_key))",
         "else base64.b64decode(expected_public_key, validate=True))")],
    "RV-3 the agent's pinned key read leniently": [
        ("src/tgos/agent/agent.py", "raw = strict_b64decode(pinned_key)", "raw = __import__('base64').b64decode(pinned_key, validate=True)")],
    "RV-3 unb64 lenient (session request fields)": [
        ("src/tgos/evidence.py", "    return None if text is None else strict_b64decode(text)",
         "    return None if text is None else base64.b64decode(text, validate=True)")],
    "RV-3 evidence fields lenient": [
        ("src/tgos/evidence.py", "    try:\n        return strict_b64decode(text)\n",
         "    try:\n        return base64.b64decode(text, validate=True)\n")],
    "RE-5 no size limit on the EK certificate": [
        ("src/tgos/verifier/service.py", "        if cert is not None and len(cert) > MAX_CERTIFICATE:",
         "        if False:")],
    "from_json reads with plain json.loads": [
        ("src/tgos/evidence.py", "        return cls.from_dict(strict_json_loads(text))", "        return cls.from_dict(json.loads(text))")],
}


def main() -> int:
    caught = 0
    for name, edits in MUTANTS.items():
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            work = Path(tmp)
            shutil.copytree(REPO / "src", work / "src")
            shutil.copytree(REPO / "data", work / "data")
            for rel, old, new in edits:
                f = work / rel
                text = f.read_text()
                if text.count(old) != 1:
                    print(f"{name}: MUTANT NOT APPLICABLE ({rel}: {old[:60]!r} found {text.count(old)} times)")
                    return 2
                f.write_text(text.replace(old, new))
            p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-x",
                                "tests/test_audit_verifier.py"], cwd=REPO, capture_output=True, text=True,
                               env=dict(os.environ, PYTHONPATH=str(work / "src")))
            last = (p.stdout.strip().splitlines() or ["?"])[-1]
            failed = [line.split(" ")[1] for line in p.stdout.splitlines() if line.startswith("FAILED ")]
            ok = p.returncode != 0
            caught += ok
            print(f"{'CAUGHT ' if ok else 'MISSED '} {name}: {last}" + (f" (first: {failed[0].split('::')[-1]})" if failed else ""))
    print(f"{caught} of {len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
