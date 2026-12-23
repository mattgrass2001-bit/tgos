"""Do the released programs read the list of the version after 0.1.10 as before? From the repository's root, with the tags fetched:

    PYTHONPATH=src:tests python3 evidence/fixes/way-back/old-programs.py [COMMIT that writes the list; without it, the working tree]
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import test_failed_updates as t

PROGRAM = "image/files/usr/libexec/tgos/tgos-failed-updates"
FAILED = "sha256:" + "d" * 64
TMP = tempfile.TemporaryDirectory()
GOES = Path(TMP.name)


def program(commit):
    """The program of COMMIT on this PC: the same /var, and nobody shuts down."""
    f = GOES / f"program-{commit or 'now'}"
    f.write_bytes(subprocess.run(["git", "show", f"{commit}:{PROGRAM}"], check=True, capture_output=True).stdout if commit else Path(PROGRAM).read_bytes())
    t.SCRIPT = f
    m = t.module()
    m.STATE, m.BEFORE, m.logged = GOES / "failed-updates.json", GOES / "run", []
    m.log = lambda prio, msg: m.logged.append(msg)
    return m


new = program(sys.argv[1] if len(sys.argv) > 1 else "")
for tag in ("v0.1.8", "v0.1.9", "v0.1.10"):
    new.save([{"digest": FAILED, "version": t.v("0.1.13"), "failed_at": "2026-12-20T00:00:00Z"}])
    t.daily_update(new, t.on(new, t.PC([t.dep(t.v("0.1.12"), t.NEXT, booted=True)])), t.BAD, t.v("0.1.11"))      # 0.1.12 refuses it, because it is older
    old = program(tag)
    for what, digest, version in (("0.1.11, which 0.1.12 only refused", t.BAD, t.v("0.1.11")), ("0.1.13, which failed here", FAILED, t.v("0.1.13"))):
        pc = t.on(old, t.PC([t.dep(t.v(tag[1:]), t.GOOD, booted=True)]))
        t.daily_update(old, pc, digest, version)
        print(f"{tag}, {what}: {'loaded' if pc.next_start() == digest else 'removed again'}")
