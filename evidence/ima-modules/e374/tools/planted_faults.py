"""Planted faults for E-374 (K-12, D-133): each fault weakens the module check, the list, its tool or the way the bound IMA
entries reach the check, and must make tests/test_kernel_modules.py fail.
Run from the repository's root: python3 evidence/ima-modules/e374/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
KM, CHK, IMA = "src/tgos/policy/kernelmodules.py", "src/tgos/policy/checks.py", "src/tgos/eventlog/ima.py"
SVC, COL, TOOL = "src/tgos/verifier/service.py", "src/tgos/status/collectors.py", "tools/kernelmodules.py"
FAULTS = [
    # judge()
    (KM, "a file entry known by its name", "            if kernel.files.get(digest.hex()) is None:\n",
     "            if kernel.files.get(digest.hex()) is None and not any(e.name.endswith('/' + p) "
     "for p in kernel.files.values()):\n"),
    (KM, "a file entry known by a compressed module's contents", "            if kernel.files.get(digest.hex()) is None:\n",
     "            if kernel.received(digest.hex()) is None:\n"),
    (KM, "a buffer's digest not checked against the buffer", "        if hashlib.sha256(buf).digest() != digest:\n",
     "        if False:\n"),
    (KM, "init_module's buffer length not checked", "            if len(buf) != 32:\n", "            if False:\n"),
    (KM, "the kernel's version taken at any entry", "            if e.index == 1:\n", "            if True:\n"),
    (KM, "another kernel's version accepted", "                if text == kernel.kernel_version:\n",
     "                if True:\n"),
    (KM, "a loaded policy taken for any other buffer", "        elif name == POLICY_LOADED:\n",
     "        elif name == 'never':\n"),
    (KM, "a violation passed over", '            f.add_open(f"entry {e.index} is a violation (IMA could not record what was read)")\n',
     ""),
    (KM, "entries in another PCR judged", "        if e.pcr != IMA_PCR:\n", "        if False:\n"),
    (KM, "a SHA-1 digest compared", '        if algo != "sha256" or len(digest) != 32:\n', "        if len(digest) != 32:\n"),
    (KM, "an fs-verity digest compared", 'not e.fields[0].startswith(b"ima:"):\n', "False:\n"),
    (KM, "boot_aggregate judged as a module", "    for e in entries[1:]:\n", "    for e in entries:\n"),
    (KM, "an empty buffer taken for a buffer", "    return fields[i] if i < len(fields) and fields[i] else None\n",
     "    return fields[i] if i < len(fields) else None\n"),
    (KM, "unknown entries past the cap not counted", "        self.unknown_count += 1\n", ""),
    (KM, "an unknown entry after an opener taken as firm (RK12-1)", "        if not self.open_count:\n            self.unknown_firm += 1\n",
     "        self.unknown_firm += 1\n"),
    (KM, "openers not capped (RK12-2)", "        if len(self.open) < MAX_SHOWN:\n            self.open.append(why)\n",
     "        self.open.append(why)\n"),
    (KM, "an unknown entry's whole path shown (RK12-7)", 'shown(name.rsplit("/", 1)[-1])', "shown(name)"),
    (KM, "names shown as they are", '    text = "".join(c if " " <= c <= "~" else "?" for c in name[:SHOWN])\n',
     "    text = name[:SHOWN]\n"),
    (KM, "ima_tcb matched as a whole name only (RK12-6)", "not name.startswith(IMA_PREFIX_WORDS)",
     "name not in IMA_PREFIX_WORDS"),
    (KM, "ima_policy=tcb taken for critical_data", 't == "critical_data" for t in', 't in ("critical_data", "tcb") for t in'),
    (KM, "a withdrawal in one list lost in the union", '        withdrawn = next((k.withdrawn for k in found if k.withdrawn), "")\n',
     '        withdrawn = found[0].withdrawn\n'),
    (KM, "an upper-case digest key accepted", '_HEX64 = re.compile(r"[0-9a-f]{64}")\n', '_HEX64 = re.compile(r"[0-9a-fA-F]{64}")\n'),
    (KM, "no limit on a kernel's modules", "    if not isinstance(raw, dict) or len(raw) > MAX_MODULES:\n",
     "    if not isinstance(raw, dict):\n"),
    (KM, "installed deployments' lists not read", "            if q.is_file():\n", "            if False:\n"),
    # K-12
    (CHK, "K-12 counted in the verdict", 'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6", "PM-2", "K-10")\n',
     'VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6", "PM-2", "K-10", "K-12")\n'),
    (CHK, "no intact seal needed", "    if not ctx.ima_entries or ctx.boot_seal != imamod.SEAL_OK:\n",
     "    if not ctx.ima_entries:\n"),
    (CHK, "K-12 runs without K-10's kernel", '    kver = matched.get("kernel_version") if matched else None\n',
     '    kver = matched.get("kernel_version") if matched else "7.3.6-ogc4.1.fc45.x86_64"\n'),
    (CHK, "a partly unreadable list judged (RK12-3)", "    if reference.skipped:\n", "    if False:\n"),
    (CHK, "IMA words on the line ignored", "    words = ima_words(cmd)\n", "    words = []\n"),
    (CHK, "unknown entries firm despite IMA words (RK12-1)", "    firm = 0 if words else f.unknown_firm\n",
     "    firm = f.unknown_firm\n"),
    (CHK, "a pass without critical data", "    if not f.critical_data:\n", "    if False:\n"),
    (CHK, "an unlisted module only leaves the result open", "    if withdrawn or f.wrong or firm:\n", "    if withdrawn or f.wrong:\n"),
    (CHK, "a withdrawn list not refused", "    if withdrawn or f.wrong or firm:\n", "    if f.wrong or firm:\n"),
    (CHK, "another kernel's version not refused", "    if withdrawn or f.wrong or firm:\n", "    if withdrawn or firm:\n"),
    (CHK, "an open result passes", "    if n_open:\n", "    if False:\n"),
    (CHK, "every opener in the detail (RK12-2)", '    open_text = "; ".join(opened[:3])', '    open_text = "; ".join(opened)'),
    (CHK, "K-12 applies to a General start", "    if mb is None or cmd is None or not cmd.protected:\n        return Check(\"K-12\"",
     "    if mb is None or cmd is None:\n        return Check(\"K-12\""),
    (CHK, "no local note", ' if ctx.boot_seal_detail else ""))\n    local = (" Read from this PC\'s own lists',
     ' if ctx.boot_seal_detail else ""))\n    local = ("" if True else " Read from this PC\'s own lists'),
    # the bound entries
    (IMA, "a mismatched seal carries entries", '            seal.state = SEAL_MISMATCH\n            seal.detail = ("IMA boot_aggregate (PCR 0-9 when the kernel started) differs from the TPM',
     '            seal.state = SEAL_MISMATCH\n            seal.entries = log.entries\n            seal.detail = ("IMA boot_aggregate (PCR 0-9 when the kernel started) differs from the TPM'),
    (IMA, "a mismatched seal carries entries (replay)", "        seal.state = SEAL_MISMATCH\n        seal.detail = (\"IMA boot_aggregate (PCR 0-9 when the kernel started) differs from the event log's",
     "        seal.state = SEAL_MISMATCH\n        seal.entries = log.entries\n        seal.detail = (\"IMA boot_aggregate (PCR 0-9 when the kernel started) differs from the event log's"),
    (IMA, "entries past the bound prefix (TPM's PCRs)", "            seal.entries = log.entries[:bound_entries]\n",
     "            seal.entries = log.entries\n"),
    (IMA, "entries past the bound prefix (replay)",
     "    if hmac.compare_digest(expected, digest):\n        seal.entries = log.entries[:bound_entries]\n",
     "    if hmac.compare_digest(expected, digest):\n        seal.entries = log.entries\n"),
    (IMA, "the entries in the result", '        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "entries"}\n',
     '        return {f.name: getattr(self, f.name) for f in fields(self)}\n'),
    (SVC, "the verifier does not pass the entries",
     "                          ima_entries=seal.entries if seal.state == imamod.SEAL_OK and seal.entries else None,\n", ""),
    (SVC, "the verifier passes the entries of any seal",
     "                          ima_entries=seal.entries if seal.state == imamod.SEAL_OK and seal.entries else None,\n",
     "                          ima_entries=imamod.parse(ev.ima_log).entries if ev.ima_log else None,\n"),
    (COL, "the local collector does not pass the entries",
     "    out.context.ima_entries = seal.entries if seal.state == imamod.SEAL_OK and seal.entries else None   # K-12\n", ""),
    # the tool
    (TOOL, "a whiteout ignored", '                    if base.startswith(".wh."):\n', '                    if base.startswith(".wh.") and False:\n'),
    (TOOL, "a whiteout deletes in its own layer (RK12-5)", "                        drop(gone, below=i)\n",
     "                        drop(gone)\n"),
    (TOOL, "an opaque directory hides its own layer's files", "                        drop(d, itself=False, below=i)\n",
     "                        drop(d, itself=False)\n"),
    (TOOL, "an opaque directory ignored", '                    if base == ".wh..wh..opq":\n', '                    if base == "never":\n'),
    (TOOL, "an opaque root ignored (RK12-4)", '        if below_it and (path == "" or path in self.dirs):\n',
     "        if below_it and path in self.dirs:\n"),
    (TOOL, "the directories above a path not kept", '        self.dirs.update("/".join(parts[:j]) for j in range(1, len(parts)))\n', ""),
    (TOOL, "a file or link over a directory keeps its contents (RK12-4)", "                    drop(name)\n",
     "                    drop(name, below_it=False)\n"),
    (TOOL, "writes through links not checked (RK12-4)", "                    if via is not None:\n", "                    if False:\n"),
    (TOOL, "link chains not followed", "            return _resolve(_norm(links[p][1] + \"/\" + \"/\".join(parts[j:])), links, depth + 1)\n",
     "            return _norm(links[p][1] + \"/\" + \"/\".join(parts[j:]))\n"),
    (TOOL, "a link above the modules not seen", '    return path == "" or (MODULES_DIR.rstrip("/") + "/").startswith(path + "/") or path.startswith(MODULES_DIR)\n',
     "    return path.startswith(MODULES_DIR)\n"),
    (TOOL, "a hard link to a file that is no module followed blindly",
     "                        if target not in seen:\n", "                        if target not in seen and False:\n"),
    (TOOL, "a layer's digest not checked", '        if "sha256:" + h.hexdigest() != layer["digest"]:\n', "        if False:\n"),
    (TOOL, "a member below /lib read as usual", '                    if name.startswith("lib/modules/") or name == "lib/modules":\n',
     "                    if False:\n"),
    (TOOL, "a symbolic link followed under --root", "                if not is_module(fn) or not stat.S_ISREG(os.lstat(p).st_mode):\n",
     "                if not is_module(fn) or not p.is_file():\n"),
    (TOOL, "contents recorded for an uncompressed module", '    return hashlib.sha256(data).hexdigest(), (hashlib.sha256(plain).hexdigest() if plain is not data else "")\n',
     "    return hashlib.sha256(data).hexdigest(), hashlib.sha256(plain).hexdigest()\n"),
    (TOOL, "verify takes any order", '                problems.append(f"{path}: not written as `add` writes it (run add again or rewrite it)")\n', "                pass\n"),
    (TOOL, "verify takes a kernel named twice", '    problems += [f"{v}: named {names.count(v)} times" for v in sorted(set(names)) if names.count(v) > 1]\n', ""),
    (TOOL, "a second image's modules replace the first's", "        files, unpacked = entry.setdefault(\"modules\", {}), entry.setdefault(\"unpacked\", {})\n",
     "        entry[\"modules\"], entry[\"unpacked\"] = {}, {}\n        files, unpacked = entry[\"modules\"], entry[\"unpacked\"]\n"),
]
TESTS = ["tests/test_kernel_modules.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
    try:
        path.write_text(orig.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
