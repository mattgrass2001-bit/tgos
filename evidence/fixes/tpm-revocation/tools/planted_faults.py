"""Planted faults for E-237: copy src/, tools/ and tests/ to a temp dir (data/ and evidence/ linked), apply one fault,
run tests/test_tpm_revocation.py there. A fault is caught when the run fails.
Usage: python3 planted_faults.py REPO"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
EK = "src/tgos/tpm/ekcert.py"
TOOL = "tools/tpm_roots.py"
CLI = "src/tgos/cli.py"
FAULTS = [
    ("EK certificate itself not checked", EK, "        why = store.revoked(leaf)\n", "        why = ''\n"),
    ("strict candidates not checked", EK, "                why = store.revoked(c)\n", "                why = ''\n"),
    ("pinned non-strict candidate not checked", EK, "            why = store.revoked(li)\n", "            why = ''\n"),
    ("revoked candidate only a warning", EK,
     'options.append((c, problems + [f"{c.subject.rfc4514_string()} {why}"] if why else problems, cautions))',
     'options.append((c, problems, cautions + [why] if why else cautions))'),
    ("unreadable list does not refuse", EK, "        res.problems += store.revocations.problems\n", "        pass\n"),
    ("unreadable list records no problem", EK,
     "            self.problems.append(f\"the trust set's revocation list {path}",
     "            0 and self.problems.append(f\"the trust set's revocation list {path}"),
    ("serial alone matches (no signature check)", EK, "            if signed_by(key):\n", "            if True:\n"),
    ("issuer key hash not checked", EK, "                if hashlib.sha256(spki).hexdigest() != digest:\n",
     "                if False:\n"),
    ("size limit dropped", EK, "            if len(raw) > REVOCATIONS_MAX_BYTES:\n", "            if False:\n"),
    ("list not loaded with the trust set", EK, "            self.add_revocations(found[0] / REVOCATIONS_NAME)\n",
     "            pass\n"),
    ("non-strict serial not read", EK,
     '    serial = int.from_bytes(der[fields[0][2]:fields[0][3]], "big", signed=True) if fields[0][0] == 0x02 else None',
     "    serial = None"),
    ("tool: CRL signature not checked", TOOL, "                ok = signed_by(public_key)\n",
     "                ok = True\n"),
    ("tool: delta CRL read", TOOL, '        if oid == "2.5.29.27":\n', "        if False:\n"),
    ("tool: indirect CRL read", TOOL,
     "            if idp.indirect_crl or idp.only_some_reasons or idp.only_contains_attribute_certs:",
     "            if idp.only_contains_attribute_certs:"),
    ("tool: entry for another issuer read", TOOL, '            if ext.oid.dotted_string == "2.5.29.29":\n',
     "            if False:\n"),
    ("tool: unknown critical CRL extension read", TOOL, "        elif ext.critical and oid not in _CRL_EXTENSIONS:\n",
     "        elif False:\n"),
    ("tool: CRL dated after its fetch accepted", TOOL,
     "    if crl.last_update_utc > when + dt.timedelta(days=1):\n", "    if False:\n"),
    ("tool: older CRL replaces a newer one", TOOL,
     '        if c["url"] == url and c["issuer_key_sha256"] == key_sha and c["this_update"] > _iso(crl.last_update_utc):',
     "        if False:"),
    ("tool: old entries kept on replace", TOOL,
     '    kept = [e for e in doc["revoked"] if not (e["crl"] == url and e["issuer_key_sha256"] == key_sha)]',
     '    kept = list(doc["revoked"])'),
    ("issuer name binding ignored", EK,
     "            if name is not None and issuer_der != name[0] and (issuer_text is None or issuer_text != name[1]):",
     "            if False:"),
    ("issuer name compared as DER only", EK,
     "            if name is not None and issuer_der != name[0] and (issuer_text is None or issuer_text != name[1]):",
     "            if name is not None and issuer_der != name[0]:"),
    ("only the first pinned non-strict copy tried", EK,
     "        for li in (x for x in lenient if x.issues(current) and x.signed_by(x.verified_by.public_key)):",
     "        for li in [next((x for x in lenient if x.issues(current) and x.signed_by(x.verified_by.public_key)), None)] if any(x.issues(current) for x in lenient) else []:"),
    ("revoked anchor kept", EK, "                if why:   # Microsoft's package", "                if False:   # Microsoft's package"),
    ("narrow except (RecursionError escapes)", EK,
     "        except Exception as exc:  # noqa: BLE001 - any defect, also RecursionError",
     "        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:  # noqa: BLE001 - any defect, also RecursionError"),
    ("any issuer key type accepted", EK,
     "                if not isinstance(key, (rsa.RSAPublicKey, ec.EllipticCurvePublicKey)):   # review RV37-3",
     "                if False:   # review RV37-3"),
    ("tool: entries never bound to the name", TOOL,
     "    name_sha = hashlib.sha256(issuer_der).hexdigest() if name_bound else None", "    name_sha = None"),
    ("tool: any issuer key type accepted", TOOL,
     "    if not isinstance(key, (rsa.RSAPublicKey, ec.EllipticCurvePublicKey)):     # review RV37-3",
     "    if False:     # review RV37-3"),
    ("tool: empty list RFC 5280 forbids read (depends on the cryptography release)", TOOL,
     "    empty = _empty_required_list(der)\n", "    empty = None\n"),
    ("tool: empty-list walk never finds the extension", TOOL,
     '                    if name and der[parts[-1][1]:parts[-1][2]] == b"\\x30\\x00":',
     '                    if name and der[parts[-1][1]:parts[-1][2]] == b"\\x30\\x01":'),
    ("tool: NULL-parameter CRL signature not checked", TOOL,
     "                key.verify(signature, tbs, ec.ECDSA(hash_cls()))\n", "                pass\n"),
    ("tool: NULL-parameter CRL whose two algorithms differ read", TOOL,
     "    if inner is None or outer is None or inner[0] != outer[0] or not (inner[1] or outer[1]):",
     "    if inner is None or outer is None or not (inner[1] or outer[1]):"),
    ("tool: NULL-parameter CRL with trailing bytes read", TOOL,
     "        if tag != 0x30 or cend != len(der):\n            return None\n        ttag, t0",
     "        if tag != 0x30:\n            return None\n        ttag, t0"),
    ("tool: NULL-parameter CRL with longer headers read (RV39-1)", TOOL,
     "        if not all(_minimal(der, at) for at in (0, c0, tbs_end, alg_end)):\n",
     "        if False:\n"),
    ("tool: NULL-parameter CRL with other parameters read", TOOL,
     "    if len(parts) == 2 and parts[1][0] == 0x05 and parts[1][1] == parts[1][2]:",
     "    if len(parts) == 2:"),
    ("tool: NULL-parameter CRLs not read", TOOL, "        lenient = _without_ecdsa_null(der)\n",
     "        lenient = None\n"),
    ("tool: NULL-parameter note not recorded", TOOL, "    if note:\n        record[\"encoding\"] = note",
     "    if False:\n        record[\"encoding\"] = note"),
    ("verifier start line missing", CLI, '        print("[verifier] no revocation list found', '        0 and print("[verifier] no revocation list found'),
]
caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests"):
            shutil.copytree(REPO / d, t / d)
        for d in ("data", "evidence"):
            os.symlink(REPO / d, t / d)
        f = t / rel
        text = f.read_text()
        if text.count(old) != 1:
            print(f"STALE  {name}: pattern found {text.count(old)} times"); continue
        f.write_text(text.replace(old, new))
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                            "tests/test_tpm_revocation.py"], cwd=t, env=env, capture_output=True, text=True, timeout=900)
        ok = r.returncode != 0
        caught += ok
        last = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""))
print(f"{caught} of {len(FAULTS)} caught")
