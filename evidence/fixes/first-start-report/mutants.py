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
    # only reads
    ("a command that is not read-only is run", "        if argv not in READ_ONLY:\n", "        if False:\n"),
    ("the folder is not refused when it has files", "    if out.exists() and (not out.is_dir() or any(out.iterdir())):", "    if False:"),
    ("the folder is readable by everyone", "    os.chmod(out, 0o700)", "    os.chmod(out, 0o755)"),
    ("it runs without root", "        if os.geteuid() != 0:", "        if False:"),
    # versions
    ("the same version counts as a change", "    if now and before and now > before:", "    if now and before and now >= before:"),
    ("a running version that is not the default passes", "    if entries.index(booted) != 0:", "    if False:"),
    ("a loaded update counts as a boot entry", "    entries = [d for d in deps if d.get(\"staged\") is not True]", "    entries = list(deps)"),
    ("local packages are named", "        changes = {k: len(d.get(k) or []) for k in", "        changes = {k: \",\".join(d.get(k) or []) or 0 for k in"),
    # the status check of the start
    ("the last snapshot is taken for the start's", "    first = next(((t, m) for t, m in lines if m.startswith(\"wrote \")",
     "    first = next(((t, m) for t, m in reversed(lines) if m.startswith(\"wrote \")"),
    ("met on a virtual TPM passes the start's check", "PASS if verdict == \"met\" else FAIL", "PASS if verdict.startswith(\"met\") else FAIL"),
    ("a status file of another start counts as this start's", "if meta.get(\"boot_id\") == boot_id and boot_id else", "if True else"),
    ("the saved attestation of the status file is kept", "raw[\"status-file.json\"] = json.dumps(_trim(snap), indent=2)",
     "raw[\"status-file.json\"] = json.dumps(snap, indent=2)"),
    ("no snapshot line passes", "        return Check(\"Status check during the start (tgos-status.service)\", NOT_SEEN,",
     "        return Check(\"Status check during the start (tgos-status.service)\", PASS,"),
    # the warning
    ("the warning is not looked for", "    if hits:\n        return Check(\"No Crypto", "    if False:\n        return Check(\"No Crypto"),
    ("an empty journal passes", "    if not n:\n", "    if False:\n"),
    ("a journal that does not answer passes", "    if rc is None or (rc != 0 and not out):", "    if rc is None:"),
    # tgos status now
    ("the exit code of tgos status is not read", "PASS if rc == 0 and state == \"met\" else FAIL, seen, raw)",
     "PASS if state == \"met\" else FAIL, seen, raw)"),
    ("the verdict of tgos status is not read", "PASS if rc == 0 and state == \"met\" else FAIL, seen, raw)", "PASS if rc == 0 else FAIL, seen, raw)"),
    ("the saved attestation of tgos status is kept", "raw = {\"tgos-status-now.json\": json.dumps(_trim(status), indent=2)",
     "raw = {\"tgos-status-now.json\": json.dumps(status, indent=2)"),
    # the graphics card
    ("amdgpu.runpm=0 passes", "PASS if off and on and not runpm0 else FAIL", "PASS if off and on else FAIL"),
    ("a card left to power down passes", "PASS if off and on and not runpm0 else FAIL", "PASS if off and not runpm0 else FAIL"),
    ("the rule's line is not looked for", "PASS if off and on and not runpm0 else FAIL", "PASS if on and not runpm0 else FAIL"),
    ("cards of other makers are counted", "        if rd(\"vendor\").lower() == \"0x1002\" and rd(\"class\")", "        if rd(\"class\")"),
    ("AMD devices that are not displays are counted", " and rd(\"class\").lower().startswith(\"0x03\"):", ":"),
    # greenboot
    ("a fallback passes", "PASS if passed and not fallback else FAIL", "PASS if passed else FAIL"),
    ("a check that did not pass passes", "PASS if passed and not fallback else FAIL", "PASS if not fallback else FAIL"),
    ("every variable of GRUB's environment is reported", "        if sep and k in GRUB_VARS:", "        if sep:"),
    ("no lines of the health check fail instead of not seen", "    if not lines:\n        return Check(\"greenboot", "    if False:\n        return Check(\"greenboot"),
    ("the glued line is not found", "glued = \"save_env boot_success###\" in", "glued = \"save_env boot_success ###\" in"),
    # boot entries
    ("a key file that is not current passes", "st.get(\"up_to_date\") is True and key == \"current\"", "st.get(\"up_to_date\") is True"),
    ("a General block that is not up to date passes", "st.get(\"up_to_date\") is True and key == \"current\"", "key == \"current\""),
    ("the exit code of tgos bootentries is not read", "    ok = rc == 0 and st.get", "    ok = st.get"),
    # the event log
    ("LAML read at the wrong place", "struct.unpack_from(\"<I\", table, 64)[0]", "struct.unpack_from(\"<I\", table, 60)[0]"),
    ("a table shorter than its log area is read", " or struct.unpack_from(\"<I\", table, 4)[0] < 76", ""),
    ("another table is taken for TPM2", " or table[:4] != b\"TPM2\"", ""),
    ("a full log area passes", "PASS if room > 0 else FAIL", "PASS if room >= 0 else FAIL"),
    # the system
    ("failed units pass", "return Check(\"Start of the system\", FAIL if units else PASS, seen, raw)", "return Check(\"Start of the system\", PASS, seen, raw)"),
    ("systemctl that does not answer passes", "    if frc != 0:\n", "    if False:\n"),
    # what never reaches the folder
    ("UUIDs are kept", "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-", "[0-9a-fA-F]{9}-[0-9a-fA-F]{4}-"),
    ("MAC addresses are kept", "([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])", "([0-9A-Fa-f]{2}[:-]){6}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])"),
    ("home folders are kept", "(re.compile(r\"(/var)?/home/", "(re.compile(r\"(/var)?/homes/"),
    ("disk ids are kept", "(?:(?:ata|nvme|usb|scsi)-[A-Za-z0-9]+[_.]", "(?:(?:atx|nvme|usb|scsi)-[A-Za-z0-9]+[_.]"),
    ("e-mail addresses are kept", "\"<e-mail>\"),", "\"<e-mail>\")][:-1] + [(re.compile(r\"$^\"), \"\"),"),
    ("certificates are kept", "-----BEGIN [A-Z ]+-----.*?-----END [A-Z ]+-----", "-----BEGIN NOTHING-----"),
    ("the names are not replaced", "        for rx in word:\n            text = rx.sub(\"user\", text)", "        for rx in word:\n            pass"),
    ("the user names of /etc/passwd are not taken", "            users.add(f[0])\n", "            pass\n"),
    ("the kernel's host name is not taken", "    for p in (\"/etc/hostname\", \"/proc/sys/kernel/hostname\"):", "    for p in (\"/etc/hostname\",):"),
    ("a default host name is replaced", "\"localhost.localdomain\", \"bazzite\",", "\"localhost.localdomain\","),
    ("the EK certificate is stored", "    raw[\"tpm-properties-fixed.txt\"] += f\"\\n{ek}\\n\"",
     "    raw[\"tpm-properties-fixed.txt\"] += f\"\\n{ek}\\n{pc.ek().hex()}\\n\""),
    # the search and the exit
    ("a private leftover does not stop the commit", "    if hits:\n        return 3", "    if False:\n        return 3"),
    ("the search does not look for the names", "            if PRIVATE.search(line) or any(rx.search(line) for rx in word):", "            if PRIVATE.search(line):"),
    ("data- is taken for a disk id", "|(?<![A-Za-z0-9])(ata|wwn)-|", "|(ata|wwn)-|"),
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
