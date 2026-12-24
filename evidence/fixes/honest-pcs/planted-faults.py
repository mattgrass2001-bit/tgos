"""Planted faults: each must make at least one test fail (E-910 to E-915). From the root of the repository:
`python3 evidence/fixes/honest-pcs/planted-faults.py [words of one fault]`. About ten minutes with four processors."""
import concurrent.futures as cf, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
EK, AG, BF, CH, DE, KM, CL = ("src/tgos/tpm/ekcert.py", "src/tgos/agent/agent.py", "src/tgos/policy/bootfiles.py", "src/tgos/policy/checks.py",
                              "src/tgos/policy/deployment.py", "src/tgos/policy/kernelmodules.py", "src/tgos/cli.py")
WG, TB, TD, TK = "src/tgos/whygame.py", "tools/bootfiles.py", "tools/deployments.py", "tools/kernelmodules.py"
PL, SE = "src/tgos/dashboard/plain.py", "src/tgos/session.py"
TESTS = {EK: ("test_ek_not_strict_der", "test_audit_ekcert", "test_tpm_revocation", "test_maker_certificate_service"),
         AG: ("test_maker_certificate_service", "test_certificate_reading", "test_review_regressions"),
         BF: ("test_boot_files", "test_maker_certificate_service"), CH: ("test_boot_files", "test_baseline", "test_maker_certificate_service"),
         DE: ("test_deployment_pin",), KM: ("test_kernel_modules",), CL: ("test_boot_files", "test_maker_certificate_service"),
         WG: ("test_why_game",), TB: ("test_boot_files",), TD: ("test_boot_files",), TK: ("test_boot_files",),
         PL: ("test_dashboard_plain",), SE: ("test_player_session", "test_maker_certificate_service")}
M = [
 # the certificate that is not strict DER (D-465)
 ("the signature is checked over the copy (anchor)", EK, "return named and (_signed_by(cert, self.public_key) if original is None else original.signed_by(self.public_key))", "return named and _signed_by(cert, self.public_key)"),
 ("no signature is checked under an anchor", EK, "return named and (_signed_by(cert, self.public_key) if original is None else original.signed_by(self.public_key))", "return named and (original is not None or _signed_by(cert, self.public_key))"),
 ("no signature is checked under a CA from the TPM or the store", EK, "(_issued_by(current, c) if signed is None else signed.signed_by_certificate(c))", "(signed is not None or _issued_by(current, c))"),
 ("the original counts for a CA further up too", EK, "signed = original if current is leaf else None", "signed = original"),
 ("the inner signature algorithm may differ", EK, "if split.sig_oid not in _SIG_ALGS or split.tbs_sig_oid != split.sig_oid:", "if split.sig_oid not in _SIG_ALGS:"),
 ("any names are the same", EK, "return a == b or (len(a) == len(b) and _name_in_order(a) == _name_in_order(b))", "return True"),
 ("a name's parts are compared across its SETs", EK, 'return _tlv(0x30, b"".join(_tlv(0x31, b"".join(sorted(_tlv(*m) for m in members))) for members in rdns))',
  'return _tlv(0x30, _tlv(0x31, b"".join(sorted(_tlv(*m) for members in rdns for m in members))))'),
 ("a part twice counts once", EK, 'sorted(_tlv(*m) for m in members)', 'sorted({_tlv(*m) for m in members})'),
 ("a flag TRUE is dropped too", EK, 'if len(items) == 3 and items[1] == (0x01, b"\\x00"):', "if len(items) == 3 and items[1][0] == 0x01:"),
 ("a length in a longer form gets lost", EK, 'if b"".join(_tlv(*x) for x in out) != buf:', "if False:"),
 ("a time without a zone is completed", EK, 'text[:10] + b"00Z" if tag == 0x17 and re.fullmatch(rb"[0-9]{10}Z", text)', 'text[:10] + b"00Z" if tag == 0x17 and re.match(rb"[0-9]{10}", text)'),
 ("the missing seconds are 59", EK, 'text[:10] + b"00Z"', 'text[:10] + b"59Z"'),
 ("the split reads the minute as a minute and a second", EK, "if tag == 0x17 and len(text) == 10:", "if False:"),
 ("the result does not say it", EK, "    if original is not None:                # what its issuer signed (D-465)", "    if False:"),
 ("the revocation list is not asked for such a certificate", EK, "        if original is not None:\n            return self.revocations.revoked(", "        if original is not None:\n            return \"\"\n            return self.revocations.revoked("),
 ("the revocation list knows the order in the certificate only", EK, "return self.revocations.revoked(original.serial, original.signed_by, original.issuer_der, cert.issuer.rfc4514_string())", "return self.revocations.revoked(original.serial, original.signed_by, original.issuer_der)"),
 ("the revocation list compares the bytes only", EK, "if name is not None and not _same_name(issuer_der, name[0]) and", "if name is not None and issuer_der != name[0] and"),
 ("a name of any length is sorted", EK, "return a == b or (len(a) == len(b) and _name_in_order(a) == _name_in_order(b))", "return a == b or _name_in_order(a) == _name_in_order(b)"),
 ("the leaf's key usage is read as a CA's", EK, 'split = parse_lenient_intermediate(der, "EK certificate", leaf=True)', 'split = parse_lenient_intermediate(der, "EK certificate")'),
 ("the second reason is not told", EK, "if str(second) == str(strict) or isinstance(second, _NoKnownDefect):", "if True:"),
 ("a pinned CA that is not strict does not compare the original's signature", EK, "and (_signed_by(cert, self.public_key) if original is None else original.signed_by(self.public_key)))", "and _signed_by(cert, self.public_key))"),
 ("no signature is checked under a pinned CA that is not strict", EK, "and (_signed_by(cert, self.public_key) if original is None else original.signed_by(self.public_key)))", "and (original is not None or _signed_by(cert, self.public_key)))"),
 ("a name's part may be of any type", EK, '_one(_tlv(*rdn), 0x31, "a part of a name")', 'rdn[1]'),
 # the kept certificate (D-468)
 ("any certificate is kept and used", EK, "return _same_key(_load_leaf(der)[0], parse_public(ek_public))", "return _load_leaf(der)[0] is not None"),
 ("a kept copy for another TPM is used", AG, "if copy is not None and not certifies(copy, ek):", "if False:"),
 ("the service is asked each time", AG, "if copy is not None and 0 <= age < KEPT_FOR:", "if False:"),
 ("the service is never asked again", AG, "if copy is not None and 0 <= age < KEPT_FOR:", "if copy is not None:"),
 ("a clock that went back keeps it for good", AG, "if copy is not None and 0 <= age < KEPT_FOR:", "if copy is not None and age < KEPT_FOR:"),
 ("without an answer there is no certificate", AG, "return sent if good or copy is None else copy", "return sent"),
 ("an answer for another TPM is kept", AG, "good = sent is not None and certifies(sent, ek)", "good = sent is not None"),
 ("the copy is not written", AG, "            _write_atomic(kept, sent)\n", "            pass\n"),
 ("a refused copy counts for its month", AG, 'if isinstance(said, dict) and said.get("ok") is False:', "if False:"),
 ("every copy is asked for again", AG, 'if isinstance(said, dict) and said.get("ok") is False:', "if True:"),
 ("any answer of the verifier about the certificate stops the proof", AG, 'if isinstance(said, dict) and said.get("ok") is False:', 'if said is not None and said.get("ok") is False:'),
 ("a copy that cannot be made old stays for its month", AG, "        with contextlib.suppress(OSError):\n            kept.unlink()\n", "        pass\n"),
 ("without a kept copy a refusal stops the proof", AG, "    except FileNotFoundError:\n        return False\n    except OSError:\n        with contextlib.suppress(OSError):\n            kept.unlink()\n", "    except PermissionError:\n        kept.unlink()\n"),
 ("the next question uses the refused certificate", AG, "self.stale = _refused_ek_certificate()", "_refused_ek_certificate()"),
 ("the next question uses the refused certificate (session)", SE, "if attester.stale: ", "if False: "),
 ("a refused certificate's keys are left behind (session)", SE, ": ask for it again (D-468)\n                        attester.close()\n", ": ask for it again (D-468)\n"),
 ("a maker without a service is told to try again", AG, "if NO_SERVICE in str(exc) else", "if False else"),
 ("no advice to try again", AG, 'f"the maker\'s service gave none: {_cut(str(exc))}. {TRY_AGAIN}"', 'f"the maker\'s service gave none: {_cut(str(exc))}"'),
 ("a pipe is read", AG, "if stat.S_ISREG(found.st_mode) and found.st_size <= KEPT_MAX:", "if found.st_size <= KEPT_MAX:"),
 ("a file of any size is read", AG, "if stat.S_ISREG(found.st_mode) and found.st_size <= KEPT_MAX:", "if stat.S_ISREG(found.st_mode):"),
 ("a copy that cannot be kept stops the proof", AG, "    with contextlib.suppress(OSError):                      # a copy", "    with contextlib.suppress(KeyError):                      # a copy"),
 ("a missing answer file stops the proof", AG, "    raw = b\"\"\n    with contextlib.suppress(OSError):", "    raw = b\"\"\n    with contextlib.suppress(KeyError):"),
 ("others can read the copy", AG, "            _write_atomic(kept, sent)\n", "            _write_atomic(kept, sent, 0o644)\n"),
 ("a service that is away is asked at every proof", AG, "            os.utime(kept) ", "            pass; 0 and os.utime(kept) "),
 ("Intel's empty line", AG, "    text = raw.strip()\n    if text.startswith", "    text = raw\n    if text.startswith"),
 ("no reason is sent for an answer that is no certificate", AG, "    if cert is None:\n        start = ", "    if False:\n        start = "),
 ("an empty list gets the advice about changed files", BF, '        f.cause = "list unreadable"\n', ""),
 # withdrawals and lists (D-466, D-467)
 ("a withdrawal that cannot be read is dropped", BF, "                if _may_withdraw(raw):", "                if False:"),
 ("a misspelled key is dropped", BF, "    if misplaced:\n        raise ValueError", "    if False:\n        raise ValueError"),
 ("an entry without a kernel's name refuses nobody", BF, "                    else:\n                        unusable.append(why)", "                    else:\n                        pass"),
 ("only the entry's own words count", BF, 'or raw.get("withdrawn", "") != "" or bool(misplaced_withdrawal(raw))', 'or raw.get("withdrawn", "") != ""'),
 ("every entry that cannot be read refuses its kernel", BF, 'return not isinstance(raw, dict) or raw.get("withdrawn", "") != "" or bool(misplaced_withdrawal(raw))', "return True"),
 ("entries after the limit refuse nobody", BF, '            unusable.append(f"{path.name}: more than {MAX_ENTRIES} entries")\n', ""),
 ("a withdrawal outside the entries is dropped", BF, 'if withdrawal_keys({k: v for k, v in data.items() if k != "entries"}):', "if False:"),
 ("a withdrawal outside the entries is dropped (deployments)", DE, 'if withdrawal_keys({k: v for k, v in data.items() if k != "entries"}):', "if False:"),
 ("a withdrawal outside the kernels is dropped (kernel modules)", KM, 'if withdrawal_keys({k: v for k, v in data.items() if k != "kernels"}):', "if False:"),
 ("a withdrawal deeper in an object is not seen", BF, "                todo.append(v)\n", ""),
 ("a withdrawal deeper in a list is not seen", BF, "            todo += x\n", "            pass\n"),
 ("only one name of the key counts", BF, 'if "withdr" in like or any(len(w) < 20 and difflib.get_close_matches(w, ["withdrawn"], cutoff=0.8) for w in words):', 'if like == "withdrawn":'),
 ("a misspelling without withdr is not seen", BF, 'if "withdr" in like or any(len(w) < 20 and difflib.get_close_matches(w, ["withdrawn"], cutoff=0.8) for w in words):', 'if "withdr" in like:'),
 ("a misspelled word among others is not seen", BF, 'words = {like, *re.split("[^a-z]+", like)}', "words = {like}"),
 ("the kernel file's digest does not count for what cannot be read", BF, "                            refused.setdefault(file.strip().lower(), why)\n", "                            pass\n"),
 ("the kernel file's digest does not count for a withdrawal", BF, "(e.vmlinuz_authenticode_sha256 in same or e.vmlinuz_sha256 in same)), None)", "e.vmlinuz_authenticode_sha256 in same), None)"),
 ("a withdrawal with its two digests exchanged withdraws nothing", BF, "(e.vmlinuz_authenticode_sha256 in same or e.vmlinuz_sha256 in same)), None)", "(e.vmlinuz_authenticode_sha256 == authenticode_sha256 or e.vmlinuz_sha256 in same[1:])), None)"),
 ("a missing own list says nothing where other versions' lists are", BF, "    if extras and not is_there(base): ", "    if False: "),
 ("a verifier's own list in a bad state is replaced", BF, "    return sibling if src and is_there(sibling) else default\n", "    return sibling if src and sibling.exists() else default\n"),
 ("a verifier's own list is replaced when the shim allowlist is missing", BF, '.removesuffix(" (missing)").removesuffix(" (unreadable)")', ""),
 ("a link to nothing is no list (deployments)", DE, "            if is_there(path):", "            if False:"),
 ("a link to nothing is no list (kernel modules)", KM, "            if is_there(path):", "            if False:"),
 ("a damaged part is not named where nothing names the deployment", DE, "        f.unlisted, f.list_unreadable = True, bool(reference.skipped)\n", "        f.unlisted = True\n"),
 ("the signed result does not say that a list is damaged", CH, '    evidence["list_unreadable"] = damaged\n', ""),
 ("the dashboard's K-11 does not say it", PL, 'row.evidence.get("list_unreadable") is True:', "False:"),
 ("the player is told to repair the verifier's list", CH, '    whose = "" if local else "verifier_"\n', '    whose = ""\n'),
 ("a PC is told to ask whoever runs the verifier", CH, '    whose = "" if local else "verifier_"\n', '    whose = "verifier_"\n'),
 ("the title blames the PC for a verifier's damaged list", WG, '("verifier_files_unreadable", LIST_DAMAGED), ', ""),
 ("a list that is a directory is no list", BF, "        os.lstat(path)\n", "        return Path(path).is_file()\n"),
 ("a link to nothing is no list", BF, '            if is_there(path):\n                return cls._unreadable(path, "a link to nothing")\n', ""),
 ("K-11 fails for a damaged list", CH, "UNKNOWN if own or damaged or", "UNKNOWN if own or"),
 ("K-11 is unknown for a withdrawn deployment too", CH, "finding is not None and finding.list_unreadable ", "finding is not None "),
 ("the unreadable part is not named to the PC", CH, 'REMEDIATION[f"{whose}files_part_unreadable"] + " " if reference.skipped else', '"" if reference.skipped else'),
 ("a log that proves nothing gets an advice about the list", CH, '        f.cause = "" ', "        pass  "),
 ("two Authenticode digests of one kernel version", TB, "        if len(auths) > 1:          # one of them belongs to no kernel", "        if False:          # one of them belongs to no kernel"),
 ("a misspelled key in the list passes the check", TB, "    problems = lst.skipped + _unknown_keys(path)\n", "    problems = list(lst.skipped)\n"),
 ("a tool writes a list again that has a key twice (boot files)", TB, 'data = strict_json_loads(path.read_text(encoding="utf-8"))', 'data = json.loads(path.read_text(encoding="utf-8"))'),
 ("a tool writes a list again that has a key twice (deployments)", TD, 'data = strict_json_loads(path.read_text(encoding="utf-8"))', 'data = json.loads(path.read_text(encoding="utf-8"))'),
 ("a tool writes a list again that has a key twice (kernel modules)", TK, 'data = strict_json_loads(path.read_text(encoding="utf-8"))', 'data = json.loads(path.read_text(encoding="utf-8"))'),
 ("two Authenticode digests of one file", TB, "        if len(auths) > 1:          # a file has one", "        if False:          # a file has one"),
 ("the title blames the PC for a withdrawn version", WG, 'if REMEDIATION[advice] in fix:', "if False:"),
 ("a list that cannot be read counts as none", BF, '{}, [f"{path.name}: {why}"])', "{}, [])"),
 ("a union loses the refused kernels", BF, "            refused = {**lst.refused, **refused}\n", ""),
 ("a union loses the unreadable parts", BF, "            unusable += lst.unusable\n", ""),
 ("the last of two keys wins (boot files)", BF, 'data = strict_json_loads(blob.decode("utf-8"))', 'data = __import__("json").loads(blob.decode("utf-8"))'),
 ("the last of two keys wins (deployments)", DE, 'data = strict_json_loads(blob.decode("utf-8"))', 'data = __import__("json").loads(blob.decode("utf-8"))'),
 ("the last of two keys wins (kernel modules)", KM, 'data = strict_json_loads(blob.decode("utf-8"))', 'data = __import__("json").loads(blob.decode("utf-8"))'),
 ("K-11 passes over an unreadable part", DE, "if named and reference.skipped:", "if False:"),
 ("the newest release goes by its text", BF, 'key=lambda r: [int(n) for n in r.split(".")]', "key=str"),
 ("a verifier blames the player", CH, "wk, local=ctx.mode == \"local\"))", "wk, local=True))"),
 ("the PC's own list is called old", CH, "wk, local=ctx.mode == \"local\"))", "wk, local=False))"),
 ("a withdrawn version gets the advice about changed files", CH, '{"withdrawn": REMEDIATION["files_withdrawn"], ', "{"),
 ("a damaged list gets the advice about changed files", CH, '"list unreadable": REMEDIATION[f"{whose}files_unreadable"]}', "}"),
 ("tgos verifier does not say that nothing passes", CL, "    elif files.unusable:\n", "    elif False:\n"),
 ("tgos verifier does not say what it cannot read", CL, "    for item in files.skipped:                   # D-466: never dropped without a word\n", "    for item in ():\n"),
 # CPU-1 (D-469)
 ("a processor with none of the three gets no CPU-1", CH, "    if cpu_flags or rt.cpu_vendor: ", "    if cpu_flags: "),
 ("a missing UMIP fails", CH, 'bad = cleared or bool({"smep", "smap"} & set(missing))', "bad = bool(missing)"),
 ("a missing SMAP warns", CH, 'bool({"smep", "smap"} & set(missing))', 'bool({"smep"} & set(missing))'),
 ("a missing SMEP warns", CH, 'bool({"smep", "smap"} & set(missing))', 'bool({"smap"} & set(missing))'),
 ("clearcpuid= is not looked at", CH, "cleared = bool(missing) and cmd is not None and (", "cleared = False and ("),
 ("clearcpuid= is looked for as the kernel's parameters are", CH, ' or any(w.startswith("clearcpuid=") for w in cmd.x86_words()))', ")"),
 ("clearcpuid= fails CPU-1 where nothing is missing", CH, "cleared = bool(missing) and cmd is not None and (", "cleared = cmd is not None and ("),
 ("a missing UMIP passes without a word", CH, "FAIL if bad else WARN if missing else PASS, \"runtime\",\n                  said", "FAIL if bad else PASS, \"runtime\",\n                  said"),
 ("the signed check does not list what is missing", CH, '                  {"missing": missing}))\n', '                  {"missing": []}))\n'),
]


def run(m):
    name, path, old, new = m
    d = Path(tempfile.mkdtemp(prefix="mut-"))
    try:
        shutil.copytree(ROOT / "src", d / "src", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "tests", d / "tests", ignore=shutil.ignore_patterns("__pycache__"))     # softpc.py starts the code beside it
        shutil.copytree(ROOT / "tools", d / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        for x in ("data", "image", "packaging", "docs", "evidence", "lab", "bench", "examples", "pyproject.toml"):
            if (ROOT / x).exists():
                (d / x).symlink_to(ROOT / x)
        f = d / path
        assert f.resolve().is_relative_to(d.resolve()), f          # never through a link into the repository
        t = f.read_text()
        assert t.count(old) == 1, (name, t.count(old))
        f.write_text(t.replace(old, new))
        p = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *(f"tests/{x}.py" for x in TESTS[path])],
                           cwd=d, env=dict(os.environ, PYTHONPATH=str(d / "src")), capture_output=True, text=True, timeout=900)
        failed = [ln.split(" - ")[0].split("::")[-1] for ln in p.stdout.splitlines() if ln.startswith("FAILED")]
        return name, p.returncode, failed[:1] or [p.stdout[-300:]]
    finally:
        shutil.rmtree(d)


if __name__ == "__main__":
    M = [m for m in M if len(sys.argv) < 2 or sys.argv[1] in m[0]]
    caught = 0
    with cf.ThreadPoolExecutor(int(os.environ.get("JOBS", "4"))) as ex:
        for name, rc, failed in ex.map(run, M):
            caught += rc == 1
            print("CAUGHT" if rc == 1 else "NOT CAUGHT", "|", name, "|", *failed, flush=True)
    print(caught, "of", len(M), "caught")
