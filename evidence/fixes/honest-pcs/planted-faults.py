"""Planted faults: each must make at least one test fail (E-910 to E-915). From the root of the repository:
`python3 evidence/fixes/honest-pcs/planted-faults.py [words of one fault]`. About half an hour with four processors."""
import concurrent.futures as cf, os, queue, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
EK, AG, BF, CH, DE, KM, CL = ("src/tgos/tpm/ekcert.py", "src/tgos/agent/agent.py", "src/tgos/policy/bootfiles.py", "src/tgos/policy/checks.py",
                              "src/tgos/policy/deployment.py", "src/tgos/policy/kernelmodules.py", "src/tgos/cli.py")
ME, WK, KF = "src/tgos/policy/measured.py", "src/tgos/policy/wellknown.py", "src/tgos/policy/kernelfixes.py"
WG, TB, TD, TK, RV = "src/tgos/whygame.py", "tools/bootfiles.py", "tools/deployments.py", "tools/kernelmodules.py", "tools/refvalues.py"
PL, SE = "src/tgos/dashboard/plain.py", "src/tgos/session.py"
TESTS = {EK: ("test_ek_not_strict_der", "test_audit_ekcert", "test_tpm_revocation", "test_maker_certificate_service"),
         AG: ("test_maker_certificate_service", "test_certificate_reading", "test_review_regressions"),
         BF: ("test_boot_files", "test_maker_certificate_service"), CH: ("test_boot_files", "test_baseline", "test_maker_certificate_service", "test_deployment_pin"),
         DE: ("test_deployment_pin", "test_boot_files"), KM: ("test_kernel_modules", "test_boot_files"),
         CL: ("test_boot_files", "test_maker_certificate_service", "test_refusal_dates", "test_player_session"), ME: ("test_refusal_dates", "test_boot_files", "test_grub_fixes"), RV: ("test_refusal_dates",), WK: ("test_boot_files", "test_refusal_dates"), KF: ("test_boot_files", "test_kernel_fixes"),
         WG: ("test_why_game",), TB: ("test_boot_files",), TD: ("test_boot_files", "test_deployments_tool"), TK: ("test_boot_files",),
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
 ("a kept copy for another TPM is used", AG, "and certifies(copy := kept.read_bytes(), ek):", "and (copy := kept.read_bytes()):"),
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
 ("without a kept copy the service is asked at every question", AG, "        return time.monotonic() - since >= REFUSED_FOR\n", "        return True\n"),
 ("without a kept copy a refused certificate is used until the end", AG, "        return time.monotonic() - since >= REFUSED_FOR\n", "        return False\n"),
 ("an old copy counts as the better certificate", AG, "    if copy is None or copy != sent and not 0 <= age < KEPT_FOR:", "    if copy is None:"),
 ("a better certificate that is there already is not used", AG, "    if copy != sent:\n        return True\n", ""),
 ("the next question uses the refused certificate", AG, "self.stale = not stored and _refused_ek_certificate(", "self.stale = False and _refused_ek_certificate("),
 ("a refused certificate of the TPM makes a copy beside it old", AG, "self.stale = not stored and _refused_ek_certificate(", "self.stale = _refused_ek_certificate("),
 ("a maker that has none is asked at each question of a game", AG, "if before and time.monotonic() - when < NONE_FOR:", "if False:"),
 ("a maker that has none is not asked again as long as the game runs", AG, "if before and time.monotonic() - when < NONE_FOR:", "if before:"),
 ("what one TPM's maker said counts for another TPM", AG, '(_NONE or {}).get(ek, (0.0, ""))', 'next(iter((_NONE or {}).values()), (0.0, ""))'),
 ("a proof started by hand does not ask again either", AG, "    finally:\n        _NONE = None", "    finally:\n        pass"),
 ("a game's questions are not made as many proofs", CL, "        with many_proofs():", "        if True:"),
 ("an Intel TPM that made its own key gets no advice", AG, 'if ANSWERED in text and maker == "INTC" and _made_its_own_seed(w) else', "if False else"),
 ("another maker's TPM gets Intel's advice", AG, 'if ANSWERED in text and maker == "INTC" and', "if ANSWERED in text and"),
 ("without a connection Intel's advice hides that", AG, 'if ANSWERED in text and maker == "INTC" and', 'if maker == "INTC" and'),
 ("a TPM with a key from its maker counts as one that made it itself", AG, '["tpmGeneratedEPS"] == 1', '["tpmGeneratedEPS"] in (0, 1)'),
 ("the certificate at the higher range's place counts for any key", AG, "(place == EK_CERT_NV_RSA or certifies(", "(True or certifies("),
 ("the higher range's place is not looked at", AG, "for place in (EK_CERT_NV_RSA, EK_CERT_NV_RSA_HIGH):", "for place in (EK_CERT_NV_RSA,):"),
 ("a certificate for another key in the TPM counts as the TPM's own", AG, "        (w / STORED_CERT).unlink()\n", "        pass\n"),
 ("AMD's service is asked without https", AG, '"https://ftpm.amd.com/pki/aia/"', '"http://ftpm.amd.com/pki/aia/"'),
 ("the next question uses the refused certificate (session)", SE, "(not again or attester.stale)", "not again"),
 ("a certificate that was refused while the verifier went away is used again (session)", SE, "(not again or attester.stale)", "(not again or (attester.stale and \"answer\" in reply))"),
 ("a refused certificate's keys are left behind (session)", SE, "                    put_away(attester)\n", ""),
 ("a folder that cannot be removed costs the answer (session)", SE, "with contextlib.suppress(Exception):            # a folder", "with contextlib.suppress(KeyError):            # a folder"),
 ("a maker without a service is told to try again", AG, "if NO_SERVICE in said else", "if False else"),
 ("no advice to try again", AG, '. {ANSWERED if SERVICE_ERROR in said else TRY_AGAIN}")', '")'),
 ("a service that answered is taken for one that cannot be reached", AG, "ANSWERED if SERVICE_ERROR in said else TRY_AGAIN", "TRY_AGAIN"),
 ("the tool reads the TPM first", AG, '("-x", "-E", letter)', '("-E", letter)'),
 ("the tool is not told how to ask", AG, '("-x", "-E", letter)', '("-x",)'),
 ("a maker whose service is known is not asked there", AG, "*((address,) if address else ())], w)", "], w)"),
 ("every TPM is Intel's", AG, '    maker = _tpm_maker(w)\n', '    maker = "INTC"\n'),
 ("the maker's letters are read the wrong way round", AG, 'to_bytes(4, "big")', 'to_bytes(4, "little")'),
 ("a maker is asked at every proof while a verifier refuses", AG, "if 0 <= age < REFUSED_FOR:", "if False:"),
 ("a clock that went back keeps a refused one", AG, "if 0 <= age < REFUSED_FOR:", "if age < REFUSED_FOR:"),
 ("a pipe is read", AG, "if stat.S_ISREG(found.st_mode) and found.st_size <= KEPT_MAX and", "if found.st_size <= KEPT_MAX and"),
 ("a file of any size is read", AG, "if stat.S_ISREG(found.st_mode) and found.st_size <= KEPT_MAX and", "if stat.S_ISREG(found.st_mode) and"),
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
 ("only one name of the key counts", BF, 'if stem in like or any(len(w) < 20 and difflib.get_close_matches(w, [word], cutoff=0.8) for w in words):', 'if like == word:'),
 ("a misspelling without withdr is not seen", BF, 'if stem in like or any(len(w) < 20 and difflib.get_close_matches(w, [word], cutoff=0.8) for w in words):', 'if stem in like:'),
 ("a misspelled word among others is not seen", BF, 'words = {like, *re.split("[^a-z]+", like)}', "words = {like}"),
 ("the kernel file's digest does not count for what cannot be read", BF, "                            refused.setdefault(file.strip().lower(), why)\n", "                            pass\n"),
 ("the kernel file's digest does not count for a withdrawal", BF, "{e.vmlinuz_authenticode_sha256, e.vmlinuz_sha256, e.kernel_version} & set(same)), None)", "{e.vmlinuz_authenticode_sha256, e.kernel_version} & set(same)), None)"),
 ("only the Authenticode digest counts for a withdrawal", BF, "{e.vmlinuz_authenticode_sha256, e.vmlinuz_sha256, e.kernel_version} & set(same)), None)", "e.vmlinuz_authenticode_sha256 == authenticode_sha256), None)"),
 ("the kernel's version does not count for a withdrawal", BF, "{e.vmlinuz_authenticode_sha256, e.vmlinuz_sha256, e.kernel_version} & set(same)), None)", "{e.vmlinuz_authenticode_sha256, e.vmlinuz_sha256} & set(same)), None)"),
 ("the kernel's version does not count for what cannot be read", BF, "                            refused.setdefault(version.strip(), why)\n", "                            pass\n"),
 ("a start in another way gets the advice about changed files", BF, '        f.cause = "no kernel"\n', ""),
 ("a kernel that was signed again blames the PC", BF, 'f.cause = "" if own_list or not pcr9 else "not listed"', 'f.cause = ""'),
 ("a kernel that was signed again calls the PC's own list old", BF, 'f.cause = "" if own_list or not pcr9 else "not listed"', 'f.cause = "not listed"'),
 ("of a key that stands twice in the list of revocations the last value wins", EK, 'doc = strict_json_loads(raw.decode("utf-8")) ', 'doc = json.loads(raw.decode("utf-8")) '),
 ("the list of revocations is not looked for beside a damaged index", EK, "if os.path.lexists(d / REVOCATIONS_NAME)), None):", "if os.path.lexists(d / REVOCATIONS_NAME) and load_pinned_index(d / PINNED_INDEX_NAME)), None):"),
 ("a list of revocations that is a link to nothing is none", EK, "if os.path.lexists(d / REVOCATIONS_NAME)), None):", "if (d / REVOCATIONS_NAME).exists()), None):"),
 ("a damaged index is not named", EK, "and not load_pinned_index(index):", "and False:"),
 ("a misspelled key in the list of deployments passes the check", TD, "    problems = list(lst.skipped) + _unknown_keys(path)\n", "    problems = list(lst.skipped)\n"),
 ("a verifier tells the PC's own word about its processor as a fact", CH, 'said += " (attester-reported, not TPM-bound)" if ctx.mode == "remote" else ""', "pass"),
 ("the title blames the start files where another way of starting is the reason", WG, ', ("files_not_reached", FILES_NOT_REACHED)', ""),
 ("a missing own list says nothing where other versions' lists are", BF, "    if extras and not is_there(base): ", "    if False: "),
 ("a missing own list says nothing where other versions' lists are (deployments)", DE, "    if extras and not is_there(base): ", "    if False: "),
 ("a missing own list says nothing where other versions' lists are (kernel modules)", KM, "    if extras and not is_there(base): ", "    if False: "),
 ("a verifier's own list in a bad state is replaced", BF, "if is_there(folder / name) or", "if (folder / name).exists() or"),
 ("a verifier's own folder of lists does not count", BF, 'folders = [getattr(wk, "reference", None), ', "folders = ["),
 ("the lists beside the shim allowlist do not count", BF, "Path(shims).parent if shims else None]", "None]"),
 ("the keys do not know their folder of lists", WK, "reference if reference != DEFAULT_SHIM_ALLOWLIST.parent else None)", "None)"),
 ("a shim allowlist that is a link to nothing is replaced", WK, 'own_list(reference, "shim-allowlist.json") or DEFAULT', 'next((p for p in [reference / "shim-allowlist.json"] if p.exists()), None) or DEFAULT'),
 ("a verifier's own list of GRUB builds is replaced", ME, 'pinned_or(wk, "grub-allowlist.json", DEFAULT_GRUB_ALLOWLIST)', "DEFAULT_GRUB_ALLOWLIST"),
 ("a verifier's own list of kernel repairs is replaced", KF, "pinned_or(wk, NAME, DEFAULT_LIST)", "DEFAULT_LIST"),
 ("a refusal under another key is dropped (boot files)", BF, '    if odd := refusal_keys({k: v for k, v in raw.items() if k != "report_refusal"}):', "    if odd := []:"),
 ("a refusal under another key is dropped (GRUB)", ME, 'if misplaced := refusal_keys({k: v for k, v in e.items() if k != "refusal"}):', "if misplaced := []:"),
 ("a refusal outside the entries is dropped (GRUB)", ME, "        if odd and not extra:", "        if False:"),
 ("the last of two refusals wins (GRUB)", ME, "doc = strict_json_loads(text)", "doc = json.loads(text)"),
 ("a damaged list says the same twice (boot files)", BF, "return list(dict.fromkeys(p for part in parts for p in part))", "return [p for part in parts for p in part]"),
 ("the tool takes any JSON for a list", TB, "if not isinstance(data, dict) or data.get", "if data.get"),
 ("the log proves nothing and the row says that the list is damaged", CH, '"seal_coming", "overdue", "list_unreadable")', '"seal_coming", "overdue")'),
 ("the player is told to repair a service's list", PL, 'if row.provenance == "verifier" else (LIST_DAMAGED, LIST_TO_DO)', "if False else (LIST_DAMAGED, LIST_TO_DO)"),
 ("tgos verifier starts with a list of GRUB builds that loses a refusal", CL, "    grubs = grub_allowlist_for(wk)", "    grubs = type('', (), dict(skipped=[], source='', __len__=lambda s: 1))()"),
 ("tgos verifier does not say that an empty list lets nobody pass", CL, '("" if len(lst) else ", so NO PC passes")', '""'),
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
 ("a union loses the unreadable parts", BF, "first_only(*(lst.unusable for lst in lists))", "[]"),
 ("a union loses what the lists say of themselves", BF, "first_only(*(lst.skipped for lst in lists))", "[]"),
 ("the last of two keys wins (boot files)", BF, 'data = strict_json_loads(blob.decode("utf-8"))', 'data = __import__("json").loads(blob.decode("utf-8"))'),
 ("the last of two keys wins (deployments)", DE, 'data = strict_json_loads(blob.decode("utf-8"))', 'data = __import__("json").loads(blob.decode("utf-8"))'),
 ("the last of two keys wins (kernel modules)", KM, 'data = strict_json_loads(blob.decode("utf-8"))', 'data = __import__("json").loads(blob.decode("utf-8"))'),
 ("K-11 passes over an unreadable part", DE, "if named and reference.skipped:", "if False:"),
 ("the newest release goes by its text", BF, 'key=lambda r: [int(n) for n in r.split(".")]', "key=str"),
 ("a verifier blames the player", CH, "wk, local=ctx.mode == \"local\"))", "wk, local=True))"),
 ("the PC's own list is called old", CH, "wk, local=ctx.mode == \"local\"))", "wk, local=False))"),
 ("a withdrawn version gets the advice about changed files", CH, '{"withdrawn": REMEDIATION["files_withdrawn"], ', "{"),
 ("a damaged list gets the advice about changed files", CH, '"list unreadable": REMEDIATION[f"{whose}files_unreadable"],', ""),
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
 # the lists of other installed versions, and a verifier's own ones while it runs (D-466, points 4, 7 and 8)
 ("a list with an entry that fails the checks still names builds", ME, "        if problems:\n            builds = [replace", "        if False:\n            builds = [replace"),
 ("what such a list says against a build is lost", ME, "            builds += extra.builds\n", "            builds += [b for b in extra.builds if b.listed]\n"),
 ("a build that no list accepts is accepted for such a list", ME, "if b.listed else self._by_digest.get(b.authenticode_sha256)", "if True else None"),
 ("the last of two days of refusal counts", ME, 'for raw in e.all("refusal"):', 'for raw in [e.get("refusal")]:'),
 ("the later of two days of refusal counts", ME, "min(days, key=lambda r: r.first_day, default=None), whole", "max(days, key=lambda r: r.first_day, default=None), whole"),
 ("the last of two lists of missing fixes counts", ME, 'for listed in e.all("lacks_fixes"):', 'for listed in [e.get("lacks_fixes", [])]:'),
 ("the last of two lists of builds counts", ME, 'doc.all("entries") if extra else', '[doc.get("entries", [])] if extra else'),
 ("a day whose fixes cannot be read does not count", ME, "    return flaws, min(days,", "    return flaws, None if not flaws else min(days,"),
 ("a key twice in an entry is not named", ME, "flaws, days, whole = (), [], not _twice_anywhere(e)", "flaws, days, whole = (), [], True"),
 ("a mistake outside the entries is not named", ME, "unread = () if whole and not odd and not withdrawn else", "unread = () if whole and not withdrawn else"),
 ("a list that cannot be read at all is not named beside a listed build", ME, "                unread.append(label)\n                continue", "                continue"),
 ("a list that names no build is not named beside a listed one", ME, "                unread.append(label)\n            else:", "                pass\n            else:"),
 ("a digest that stands beside another one is accepted", ME, "authenticode_sha256=o, listed=False)", "authenticode_sha256=o)"),
 ("a refusal for the first of two digests is lost", ME, 'for o in sorted(others) if', 'for o in () if'),
 ("a list that goes away is replaced by the package's", BF, "    return seen.get(name, default)", "    return own or default"),
 ("a verifier looks for its lists only when it needs them", WK, "for name in LISTS if", "for name in () if"),
 ("a folder that is a link to nothing counts as no folder", BF, "or (is_there(folder) and not os.path.isdir(folder)) else None", "else None"),
 ("the lists are looked for beside the folder of keys as typed only", WK, ', directory.resolve().parent / "reference"]', "]"),
 ("the lists beside a link to the folder of keys are not found", WK, "Path(os.path.abspath(directory)).parent", "directory.resolve().parent"),
 ("the day of the running version's list has the last word for an initrd", BF, "min((e.report_refusal for e in same if e.report_refusal), key=lambda r: r.first_day)", "match.report_refusal"),
 ("of two lists of missing repairs of a kernel one wins", KF, 'data = strict_json_loads(blob.decode("utf-8"))', 'data = __import__("json").loads(blob.decode("utf-8"))'),
 ("the tool writes a list again that has a key twice", RV, 'doc = strict_json_loads(path.read_text(encoding="utf-8"))', 'doc = json.loads(path.read_text(encoding="utf-8"))'),
 ("a withdrawal in the shim list is read past", WK, "if odd := withdrawal_keys(doc) + refusal_keys(doc):", "if odd := refusal_keys(doc):"),
 ("a refusal in the shim list is read past", WK, "if odd := withdrawal_keys(doc) + refusal_keys(doc):", "if odd := withdrawal_keys(doc):"),
 ("of two lists of shim builds one wins", WK, 'doc = strict_json_loads(path.read_text(encoding="utf-8"))', 'doc = json.loads(path.read_text(encoding="utf-8"))'),
 ("a withdrawal in an entry of the GRUB list is read past", ME, "            withdrawn = withdrawal_keys(e)\n", "            withdrawn = []\n"),
 ("a withdrawal beside the entries of the GRUB list is read past", ME, "        if withdrawal_keys(about):", "        if False:"),
 ("a build that another version's list withdraws is still listed by it", ME, "refused, listed=not withdrawn))", "refused))"),
 ("such a list is not named beside a listed build", ME, "unread = () if whole and not odd and not withdrawn else", "unread = () if whole and not odd else"),
 ("a list with the same time is not read again", ME, "return s.st_mtime_ns, s.st_size, s.st_ino", "return s.st_mtime_ns, s.st_size, 0"),
 ("the verifier does not say which lists its folder lacks", CL, "    if absent: ", "    if False: "),
 ("the verifier does not name an unreadable GRUB list of another version", CL, "    for item in grubs.skipped:", "    for item in ():"),
]


def tests(d, path):
    p = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *(f"tests/{x}.py" for x in TESTS[path])],
                       cwd=d, env=dict(os.environ, PYTHONPATH=str(d / "src")), capture_output=True, text=True, timeout=900)
    return p.returncode, [ln.split(" - ")[0].split("::")[-1] for ln in p.stdout.splitlines() if ln.startswith("FAILED")][:1] or [p.stdout[-300:]]


def run(m):
    name, path, old, new = m
    d = COPIES.get()
    f = d / path
    t = f.read_text()
    try:
        assert t.count(old) == 1, (name, t.count(old))
        f.write_text(t.replace(old, new))
        return name, *tests(d, path)
    finally:
        f.write_text(t)
        COPIES.put(d)


if __name__ == "__main__":
    M = [m for m in M if len(sys.argv) < 2 or sys.argv[1] in m[0]]
    jobs, caught, COPIES = int(os.environ.get("JOBS", "4")), 0, queue.Queue()
    with tempfile.TemporaryDirectory(prefix="faults-") as top, cf.ThreadPoolExecutor(jobs) as ex:
        for n in range(jobs):               # whole copies, without a link into the repository
            shutil.copytree(ROOT, Path(top) / str(n), symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__"))
            COPIES.put(Path(top) / str(n))
        for path in sorted({m[1] for m in M}):              # the control: without a fault these tests pass there, or a caught fault says nothing
            code, out = tests(Path(top) / "0", path)
            if code:
                sys.exit(f"the tests of {path} fail without any fault: {out}")
        for name, code, failed in ex.map(run, M):
            caught += code == 1
            print("CAUGHT" if code == 1 else "NOT CAUGHT", "|", name, "|", *failed, flush=True)
    print(caught, "of", len(M), "caught; without a fault the same tests pass")
