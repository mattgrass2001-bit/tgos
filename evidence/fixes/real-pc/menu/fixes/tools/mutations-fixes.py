"""Put one fault at a time into the fixed src/tgos/bootentries.py and run tests/test_bootentries.py against it.
usage: python3 -I mutations-fixes.py <repository> <python with pytest>. Prints one line per fault: caught or MISSED."""
import shutil, subprocess, sys, tempfile
from pathlib import Path

repo, python = Path(sys.argv[1]), sys.argv[2]
FAULTS = {
    "F1 no View key line": ('then View key 0. Go on only if it shows{{subject}}', 'then go on{{subject}}'),
    "F1 fingerprint rows swapped": ('"fingerprint1": lead + row1, "fingerprint2": " " * len(lead) + row2',
                                    '"fingerprint1": lead + row2, "fingerprint2": " " * len(lead) + row1'),
    "F1 SHA-256 instead of SHA-1": ("digest = hashlib.sha1(der).digest()", "digest = hashlib.sha256(der).digest()[:20]"),
    "F1 upper-case hex": ('" ".join(f"{b:02x}" for b in digest[:10])', '" ".join(f"{b:02X}" for b in digest[:10])'),
    "F1 text from the running image, not the next start": ("cert = kernel_certificate(_key_roots(deps, running_root))",
                                                           "cert = kernel_certificate([running_root])"),
    "F1 key entry without a certificate": ("    if cert is not None:\n        lines += _key_entry(cert)",
                                           "    lines += _key_entry(cert or b'')"),
    "F1 Esc as the way out": ("Not so? Continue, then No (Esc would say yes), then Continue boot.",
                              "Not so? Press Esc, then Continue boot."),
    "F2 no drain": ('        "\\tuntil sleep --interruptible 1; do true; done",\n', ""),
    "F3 follows links when reading": ("os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC", "os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC"),
    "F3 blocks on a FIFO": ("os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC", "os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC"),
    "F3 any file type accepted": ("if not stat.S_ISREG(os.fstat(fd).st_mode):", "if False:"),
    "F3 fixed temporary name": ("fd, tmp = tempfile.mkstemp(prefix=KEY_TMP_PREFIX, suffix=KEY_TMP_SUFFIX, dir=esp)",
                                "tmp = str(esp / KEY_OLD_TMP); fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)"),
    "F3 leftovers removed whatever they are": ("if stat.S_ISREG(os.stat(name, dir_fd=dfd, follow_symlinks=False).st_mode):", "if True:"),
    "F3 no retry on a full partition": ("if exc.errno != errno.ENOSPC or have is None:", "if True:"),
    "F3 status ignores the key file": ("return 0 if st[\"up_to_date\"] and not st[\"errors\"] and not key_wrong else 1",
                                       "return 0 if st[\"up_to_date\"] and not st[\"errors\"] else 1"),
    "F4 no lock": ("            fcntl.flock(dfd, fcntl.LOCK_EX)\n", ""),
}
src = (repo / "src/tgos/bootentries.py").read_text()
for name, (old, new) in FAULTS.items():
    assert src.count(old) == 1, name
    with tempfile.TemporaryDirectory() as d:
        shutil.copytree(repo / "src", Path(d) / "src")
        shutil.copytree(repo / "tests", Path(d) / "tests")
        for part in ("data", "docs", "image"):
            (Path(d) / part).symlink_to(repo / part)
        (Path(d) / "src/tgos/bootentries.py").write_text(src.replace(old, new))
        r = subprocess.run([python, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_bootentries.py"], cwd=d,
                           capture_output=True, text=True, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           timeout=600)
        first = next((l.split(" - ")[0] for l in r.stdout.splitlines() if l.startswith("FAILED")), "")
        print(f"{'caught' if r.returncode else 'MISSED'}: {name}" + (f"  ({first.replace('FAILED ', '')})" if first else ""), flush=True)
