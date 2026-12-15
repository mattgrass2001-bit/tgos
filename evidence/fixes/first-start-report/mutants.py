#!/usr/bin/env python3
"""Planted faults in tools/first-start-report.py (E-225): each one in a copy of the tool and its tests, then the tests, which must fail.
A copy without a fault runs first and must pass; a fault that does not compile counts as void, not as caught. Usage, from the
repository's root: python3 evidence/fixes/first-start-report/mutants.py > evidence/fixes/first-start-report/mutants.txt (about a minute)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
T = "tools/first-start-report.py"
TEST = "tests/test_first_start_report.py"
MUTANTS = [
    # it only reads, and writes only its folder
    ("a command that is not in the list is run", "        if argv not in READ_ONLY:\n", "        if False:\n"),
    ("tpm2_getcap without the resource manager", '    ("tpm2_getcap", "-T", "device:/dev/tpmrm0", "properties-fixed"),',
     '    ("tpm2_getcap", "properties-fixed"),'),
    ("the folder is not refused when it has files", "    if out.exists() and (not out.is_dir() or any(out.iterdir())):", "    if False:"),
    ("a linked folder is taken (F4)", "    if out.is_symlink():", "    if False:"),
    ("the folder is checked only after the commands ran", "    if argv and (problem := outdir(Path(argv[0]))):",
     "    if False and (problem := outdir(Path(argv[0]))):"),
    ("the folder is readable by everyone", "        os.fchmod(top, 0o700)", "        os.fchmod(top, 0o755)"),
    ("writing follows a linked folder (F4)", "    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW", "    flags = os.O_RDONLY | os.O_DIRECTORY"),
    ("a planted file is written through (F4)", "os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW", "os.O_WRONLY | os.O_CREAT | os.O_TRUNC"),
    ("it runs without root", "        if os.geteuid() != 0:", "        if False:"),
    ("the files are not given to the person who ran sudo (F10)", "            os.fchown(fd, int(uid), int(gid))", "            pass"),
    ("the folders are not given to the person who ran sudo", "        for fd in fds.values():\n            give(fd)",
     "        for fd in []:\n            give(fd)"),
    ("a file system without owners stops it", "            pass                                            # a file system",
     "            raise                                           # a file system"),
    # the version, and whether this is its first start
    ("the same version counts as a change", "    if now and before and now > before:", "    if now and before and now >= before:"),
    ("a running version that is not the default passes", "    if entries.index(booted) != 0:", "    if False:"),
    ("a loaded update counts as a boot entry", '    entries = [d for d in deps if d.get("staged") is not True]', "    entries = list(deps)"),
    ("the other entry is the last one, a pinned one (F10)", "    other = next((d for d in entries if d is not booted), None)",
     "    other = next((d for d in reversed(entries) if d is not booted), None)"),
    ("local packages are named", "        changes = {k: len(d.get(k) or []) for k in", '        changes = {k: ",".join(d.get(k) or []) or 0 for k in'),
    ("the same boot files count as a first start (F3)", "    if before and before != now:", "    if before:"),
    ("the last command line of the previous start is read", "map(COMMAND_LINE.match, out.splitlines())",
     "map(COMMAND_LINE.match, reversed(out.splitlines()))"),
    ("the serial is taken for the boot files", "    return parts[3] if len(parts) >= 5", "    return parts[4] if len(parts) >= 5"),
    ("no ostree= path passes", '        return Check(name, NOT_SEEN, "the kernel command line has no ostree= path")',
     '        return Check(name, PASS, "the kernel command line has no ostree= path")'),
    ("no earlier start passes", "    if before_line is None:\n        return Check(name, NOT_SEEN", "    if before_line is None:\n        return Check(name, PASS"),
    ("a VM is called PHYSICAL (F3)", '    if rc == 1 and kind == "none":\n        return "PHYSICAL"', '    if True:\n        return "PHYSICAL"'),
    ("no answer is called PHYSICAL", '    if rc == 1 and kind == "none":', '    if kind in ("none", ""):'),
    # the start's own status check
    ("the last run is judged (F2)", "    first, later = runs[0], len(runs) - 1", "    first, later = runs[-1], len(runs) - 1"),
    ("every run is one (F2)", '        run = str(e.get("_SYSTEMD_INVOCATION_ID") or e.get("INVOCATION_ID") or "")', '        run = ""'),
    ("systemd's own lines of a run are a run of their own", 'e.get("_SYSTEMD_INVOCATION_ID") or e.get("INVOCATION_ID") or ""',
     'e.get("_SYSTEMD_INVOCATION_ID") or ""'),
    ("a journal without invocation ids has no run", "    return with_id or list(runs.values())", "    return with_id"),
    ("met on a virtual TPM passes the start's check", 'PASS if verdict == "met" else FAIL', 'PASS if verdict.startswith("met") else FAIL'),
    ("a status file of another start counts as this start's", 'if meta.get("boot_id") == boot_id and boot_id else', "if True else"),
    ("the saved attestation of the status file is kept", 'raw["status-file.json"] = json.dumps(_trim(snap), indent=2)',
     'raw["status-file.json"] = json.dumps(snap, indent=2)'),
    ("a first run without a snapshot passes (F2)", "        return Check(name, FAIL, f\"the unit's first run at",
     "        return Check(name, PASS, f\"the unit's first run at"),
    ("no run of the unit passes", '        return Check(name, NOT_SEEN, f"no run of the unit', '        return Check(name, PASS, f"no run of the unit'),
    ("the waited line of any run is shown (F10)", "    waited = next((m for _, m in first if m.startswith",
     "    waited = next((m for r in runs for _, m in r if m.startswith"),
    ("a start that did not wait is not named (F10)", 'm.startswith(("waited ", "did not wait "))', 'm.startswith("waited ")'),
    ("a message given as bytes is not read (F10)", "        if isinstance(msg, list):", "        if False:"),
    # the warning
    ("a sudo line counts as the warning (F11)", r'WARNING = re.compile(r":\d+: CryptographyDeprecationWarning: ")',
     'WARNING = re.compile(r"CryptographyDeprecationWarning")'),
    ("the warning is not looked for", '    if hits:\n        return Check(name, FAIL, f"{len(hits)} of', '    if False:\n        return Check(name, FAIL, f"{len(hits)} of'),
    ("an empty journal passes", '    if not lines:\n        return Check(name, NOT_SEEN, "this start', '    if False:\n        return Check(name, NOT_SEEN, "this start'),
    ("a journal that does not answer passes", "    if rc is None or (rc != 0 and not out):", "    if rc is None:"),
    # tgos status now
    ("the exit code of tgos status is not read", 'PASS if rc == 0 and state == "met" else FAIL, seen, raw)', 'PASS if state == "met" else FAIL, seen, raw)'),
    ("the verdict of tgos status is not read", 'PASS if rc == 0 and state == "met" else FAIL, seen, raw)', "PASS if rc == 0 else FAIL, seen, raw)"),
    ("the saved attestation of tgos status is kept", 'raw = {"tgos-status-now.json": json.dumps(_trim(status), indent=2)',
     'raw = {"tgos-status-now.json": json.dumps(status, indent=2)'),
    ("tgos status without JSON passes", '        return Check("sudo tgos status now", NOT_SEEN', '        return Check("sudo tgos status now", PASS'),
    # the graphics card
    ("amdgpu.runpm=0 passes", "    state = FAIL if runpm0 or FAIL in states else", "    state = FAIL if FAIL in states else"),
    ("a card left to power down passes", '            states.append(PASS if control == "on" else FAIL)', "            states.append(PASS)"),
    ("a card that powered down before the rule passes", "elif any(\"already '\" in ln for ln in mine):", "elif False:"),
    ("a card without a line of the rule passes", "            states.append(NOT_SEEN)", "            states.append(PASS)"),
    ("one card's PASS hides another's NOT SEEN (F10)", "else NOT_SEEN if NOT_SEEN in states else PASS if PASS in states else INFO",
     "else PASS if PASS in states else NOT_SEEN if NOT_SEEN in states else INFO"),
    ("a card that does not need the rule fails (F13)", '            states.append(INFO)\n            words.append(f"{slot}: not needed',
     '            states.append(FAIL)\n            words.append(f"{slot}: not needed'),
    ("a card that amdgpu does not drive is not seen", '        if driver != "amdgpu" and not mine:', "        if False:"),
    ("another card's lines are taken (F10)", '        mine = [ln for ln in said if ln.startswith(f"{slot}: ")]', "        mine = said"),
    ("cards of other makers are counted", '        if rd("vendor").lower() == "0x1002" and rd("class")', '        if rd("class")'),
    ("AMD devices that are not displays are counted", ' and rd("class").lower().startswith("0x03"):', ":"),
    # greenboot
    ("a fallback passes", "    ok = (passed and not fallback and", "    ok = (passed and"),
    ("a check that did not pass passes", "    ok = (passed and not fallback and", "    ok = (not fallback and"),
    ("the unit's Result is not read (F5)", ' and unit.get("Result") == "success"', ""),
    ("the unit's state is not read (F5)", ' and unit.get("ActiveState") == "active"', ""),
    ("boot_success is not read (F5)", 'and env.get("boot_success") == "1" and ', "and "),
    ("a count left in GRUB's environment passes", ' and env.get("boot_counter", "") == ""', ""),
    ("disarming the fallback counts as a fallback (F10)", 'if "fallback" in ln.lower() and "detected" in ln.lower()', 'if "fallback" in ln.lower()'),
    ("FALLBACK BOOT DETECTED is missed (F10)", 'if "fallback" in ln.lower() and "detected" in ln.lower()', 'if "fallback" in ln and "detected" in ln'),
    ("a check that still runs is judged (F5)", '    if unit.get("ActiveState") in ("activating", "reloading"):', "    if False:"),
    ("no lines of the health check fail", '    if not lines:\n        return Check(name, NOT_SEEN, "no journal lines',
     '    if False:\n        return Check(name, NOT_SEEN, "no journal lines'),
    ("every variable of GRUB's environment is reported", "    env = {k: v for k, v in (all_env or {}).items() if k in GRUB_VARS}",
     "    env = dict(all_env or {})"),
    ("the glued line is not found", 'glued = "save_env boot_success###" in cfg', 'glued = "save_env boot_success ###" in cfg'),
    ("a spaced line is taken for the glued one", 'glued = "save_env boot_success###" in cfg',
     'glued = "save_env boot_success###" in cfg.replace(" ###", "###")'),
    # boot entries
    ("a key file that is not current passes", 'st.get("up_to_date") is True and key == "current"', 'st.get("up_to_date") is True'),
    ("a General block that is not up to date passes", 'st.get("up_to_date") is True and key == "current"', 'key == "current"'),
    ("the exit code of tgos bootentries is not read", "    ok = rc == 0 and st.get", "    ok = st.get"),
    ("tgos bootentries without JSON passes", '        return Check("Boot entries and key file", NOT_SEEN', '        return Check("Boot entries and key file", PASS'),
    # the event log
    ("LAML read at the wrong place", '    area = struct.unpack_from("<I", table, 64)[0]', '    area = struct.unpack_from("<I", table, 60)[0]'),
    ("LASA not read", ', struct.unpack_from("<Q", table, 68)[0]', ", 1"),
    ("a log area of 0 is taken (F7)", "    return area if all(area) else None", "    return area"),
    ("a table shorter than its log area is read", ' or struct.unpack_from("<I", table, 4)[0] < 76', ""),
    ("another table is taken for TPM2", ' or table[:4] != b"TPM2"', ""),
    ("a full log area passes", "    if room > 0:", "    if room >= 0:"),
    ("MB-1 is not asked (F7)", '    if mb1 == "pass":', "    if True:"),
    ("an event log that cannot be read passes", '        return Check(name, NOT_SEEN, "the event log could not be read")',
     '        return Check(name, PASS, "the event log could not be read")'),
    # the TPM
    ("the EK certificate is stored", '    raw["tpm-properties-fixed.txt"] += f"\\n{ek}\\n"',
     '    raw["tpm-properties-fixed.txt"] += f"\\n{ek}\\n{pc.ek().hex()}\\n"'),
    ("the EK certificate's serial number is shown (F10)", "{cert.issuer.rfc4514_string() or '(empty)'}",
     "{cert.issuer.rfc4514_string() or '(empty)'}, serial {cert.serial_number}"),
    # the system
    ("failed units pass", "    return Check(name, FAIL if units else PASS, seen, raw)", "    return Check(name, PASS, seen, raw)"),
    ("systemctl that does not answer passes", "    if frc != 0:\n", "    if False:\n"),
    ("every failed unit is named (F1)", "    named = [u for u in units if IMAGE_UNITS.match(u)]", "    named = units"),
    ("the clock chip's line is not read", "    rtc = adjtime[2].strip() if len(adjtime) >= 3 else", "    rtc = adjtime[1].strip() if len(adjtime) >= 3 else"),
    # what never reaches the folder
    ("systemd's escaped dash is kept (F1)", r'(re.compile(r"\\x2d"), "-"),', '(re.compile(r"$^"), "-"),'),
    ("UUIDs are kept", "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-", "[0-9a-fA-F]{9}-[0-9a-fA-F]{4}-"),
    ("MAC addresses are kept", "([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])", "([0-9A-Fa-f]{2}[:-]){6}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])"),
    ("home folders are kept", '(re.compile(r"(/var)?/home/', '(re.compile(r"(/var)?/homes/'),
    ("disk ids are kept", "(?:(?:ata|nvme|usb|scsi|mmc)-[A-Za-z0-9]+", "(?:(?:atx|nvmx|usb|scsi|mmc)-[A-Za-z0-9]+"),
    ("e-mail addresses are kept", '"<e-mail>"),', '"<e-mail>")][:-1] + [(re.compile(r"$^"), ""),'),
    ("certificates are cut at their header only", "-----BEGIN [A-Z ]+-----.*?-----END [A-Z ]+-----", "-----BEGIN NOTHING-----"),
    ("a certificate without its end is kept (F10)", '        (re.compile(r"-----BEGIN [A-Z ]+-----"), "<certificate removed>"),\n', ""),
    ("the TPM's reset count is kept (F9)", r'(\"reset_count\":', r'(\"reset_counter\":'),
    ("the names are not replaced", '        for rx in word:\n            text = rx.sub("user", text)', "        for rx in word:\n            pass"),
    ("names are replaced in one case only", 're.I) for n in found]\n    subs = [', "0) for n in found]\n    subs = ["),
    ("the user names of /etc/passwd are not taken", "            users.add(f[0])\n", "            pass\n"),
    ("/etc/hostname is not read (F10)", '    for p in ("/etc/hostname", "/proc/sys/kernel/hostname"):', '    for p in ("/proc/sys/kernel/hostname",):'),
    ("the kernel's host name is not read", '    for p in ("/etc/hostname", "/proc/sys/kernel/hostname"):', '    for p in ("/etc/hostname",):'),
    ("a full host name's first part is not taken (F10)", '    found = {h.split(".")[0] for h in found if h} | found', "    found = set(found)"),
    ("a default host name is replaced", '"localhost.localdomain", "bazzite",', '"localhost.localdomain",'),
    ("names of two letters are replaced (F12)", "if len(n) >= 3 and n not in", "if len(n) >= 2 and n not in"),
    ("the report's own words are scrubbed (F12)", '    files = {"report.md": "\\n".join(lines),', '    files = {"report.md": scrub("\\n".join(lines)),'),
    ("the rows are not scrubbed (F10: the terminal too)", '    c.seen = " ".join(scrub(c.seen).replace("|", "/").split())',
     '    c.seen = " ".join(c.seen.replace("|", "/").split())'),
    ("raw output is not scrubbed", "        c.raw = {k: scrub(v) for k, v in c.raw.items()}", "        c.raw = dict(c.raw)"),
    ("the command line is kept as read", '"raw/cmdline.txt": scrub(cmdline_text) + "\\n"', '"raw/cmdline.txt": cmdline_text + "\\n"'),
    # the search before the commit, and the exit
    ("a private leftover does not stop the commit", "    if hits:\n        return 3", "    if False:\n        return 3"),
    ("the search does not look for the names", "            if PRIVATE.search(line) or any(rx.search(line) for rx in word):", "            if PRIVATE.search(line):"),
    ("the search looks for names in one case only", 're.I) for n in found]\n    hits = []', "0) for n in found]\n    hits = []"),
    ("the search is blind to upper case (F10)", 'BEGIN CERTIFICATE",\n                     re.I)', 'BEGIN CERTIFICATE",\n                     0)'),
    ("the search misses /home/ (F10)", 'PRIVATE = re.compile(r"/home/|', 'PRIVATE = re.compile(r"'),
    ("the search misses /var/home", "|/var/home|@", "|@"),
    ("the search misses e-mail addresses (F10)", r"|@[a-z0-9.-]+\.(com|org|net)", ""),
    ("the search misses MAC addresses (F10)", "|([0-9a-f]{2}:){5}", ""),
    ("the search misses certificates (F10)", '|BEGIN CERTIFICATE"', '"'),
    ("the search misses the escaped disk ids (F1)", r"(ata|wwn)(-|\\x2d)", "(ata|wwn)-"),
    ("data- is taken for a disk id", "(?<![A-Za-z0-9])(ata|wwn)", "(ata|wwn)"),
    ("not seen gives exit 0", "    return 1 if any(c.state in (FAIL, NOT_SEEN) for c in checks) else 0", "    return 1 if any(c.state == FAIL for c in checks) else 0"),
]


def copy(tmp: str) -> Path:
    w = Path(tmp) / "w"
    for f in (T, TEST):
        (w / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / f, w / f)
    return w


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", TEST], cwd=w, capture_output=True,
                          text=True, timeout=600)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        print(f"without a fault: {(r.stdout.strip().splitlines() or ['?'])[-1]}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            return 1
    caught = 0
    for name, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            p = w / T
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            if subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True).returncode:
                print(f"VOID         {name}: the planted fault does not compile, so it proves nothing")
                continue
            r = run(w)
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
