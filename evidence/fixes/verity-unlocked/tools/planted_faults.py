"""Planted faults for E-263 (the fs-verity migration without the sysroot lock, after the start): each must make
tests/test_verity_migrate.py fail. Run from the repository's root:
python3 evidence/fixes/verity-unlocked/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
HELPER = "image/files/usr/libexec/tgos/tgos-verity-migrate"
UNIT = "image/files/usr/lib/systemd/system/tgos-verity-migrate.service"
TIMER = "image/files/usr/lib/systemd/system/tgos-verity-migrate.timer"
BUILD = "image/build/build.sh"
FAULTS = [
    (HELPER, "the walk never runs", "    if why_not is None:\n        counts", "    if False:\n        counts"),
    (HELPER, "SHA-512", "1, FS_VERITY_HASH_ALG_SHA256, 4096, 0,", "1, 2, 4096, 0,"),
    (HELPER, "64 KiB blocks", "1, FS_VERITY_HASH_ALG_SHA256, 4096, 0,", "1, FS_VERITY_HASH_ALG_SHA256, 65536, 0,"),
    (HELPER, "the measure request", 'FS_IOC_ENABLE_VERITY = (1 << 30) | (128 << 16) | (ord("f") << 8) | 133',
     'FS_IOC_ENABLE_VERITY = (1 << 30) | (128 << 16) | (ord("f") << 8) | 134'),
    (HELPER, "EEXIST stops", "            if exc.errno == errno.EEXIST:\n                return \"had\"",
     "            if exc.errno == errno.EEXIST:\n                return \"stop:had\""),
    (HELPER, "ENOENT stops", "SKIP = (errno.ENOENT, ", "SKIP = ("),
    (HELPER, "ETXTBSY stops", "errno.ETXTBSY, errno.EFBIG)", "errno.EFBIG)"),
    (HELPER, "EFBIG stops", "errno.ETXTBSY, errno.EFBIG)", "errno.ETXTBSY)"),
    (HELPER, "EINVAL skipped", "errno.ETXTBSY, errno.EFBIG)", "errno.ETXTBSY, errno.EFBIG, errno.EINVAL)"),
    (HELPER, "EROFS skipped", "SKIP = (errno.ENOENT, ", "SKIP = (errno.EROFS, errno.ENOENT, "),
    (HELPER, "links followed", [("follow_symlinks=False", "follow_symlinks=True"),
                                ("os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dir_fd",
                                 "os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dir_fd")]),
    (HELPER, "opened before it is looked at", "        if not stat.S_ISREG(os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode):\n"
     "            return \"skipped\"                                   # a symbolic link (bare repositories keep them as objects)\n", ""),
    (HELPER, "any file type", [("        if not stat.S_ISREG(os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode):\n"
                                "            return \"skipped\"                                   # a symbolic link (bare repositories keep them as objects)\n", ""),
                               ("        if not stat.S_ISREG(os.fstat(fd).st_mode):\n            return \"skipped\"\n        try:\n            fcntl.ioctl(fd, FS_IOC_ENABLE",
                                "        try:\n            fcntl.ioctl(fd, FS_IOC_ENABLE")]),
    (HELPER, "opened writable", "os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dir_fd",
     "os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dir_fd"),
    (HELPER, "may take a terminal", "os.O_NONBLOCK | os.O_NOCTTY, dir_fd=dir_fd", "os.O_NONBLOCK, dir_fd=dir_fd"),
    (HELPER, "a read error ends the program", "        return _walk(repo, enable, counts)\n    except OSError as exc:",
     "        return _walk(repo, enable, counts)\n    except ValueError as exc:"),
    (HELPER, "greenboot's failed check ignored", 'if check.returncode == 0 and check.stdout.strip() == "failed":', "if False:"),
    (UNIT, "requires greenboot", "ConditionPathExists=/run/ostree-booted\n", "ConditionPathExists=/run/ostree-booted\nRequires=greenboot-success.target\n"),
    (HELPER, "objects/ may be a link", 'top = os.open(repo / "objects", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)',
     'top = os.open(repo / "objects", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)'),
    (HELPER, "every name", '                    if not name.endswith(".file"):\n                        continue\n', ""),
    (HELPER, "every directory", '            if len(sub) != 2 or not all(c in "0123456789abcdef" for c in sub):\n                continue\n', ""),
    (HELPER, "a stop is ignored", '                        counts["stop"] = answer[len("stop:"):]\n                        return counts',
     '                        continue'),
    (HELPER, "no private propagation", '(["mount", "--make-rprivate", "/"], ["mount", "-o", "remount,rw", "/sysroot"])',
     '(["mount", "-o", "remount,rw", "/sysroot"],)'),
    (HELPER, "remount in the system's namespace", "        os.unshare(os.CLONE_NEWNS)\n", "        pass\n"),
    (UNIT, "no memory ceiling", "MemoryHigh=512M\n", ""),
    (UNIT, "not after greenboot", "After=local-fs.target boot-complete.target greenboot-healthcheck.service tuned.service tuned-ppd.service",
     "After=local-fs.target"),
    (TIMER, "no delay", "OnBootSec=2min\n", "OnBootSec=0\n"),
    (BUILD, "still part of the start", "for u in tgos-bootentries.service tgos-bootentries-finalize.service tgos-mok-check.service tgos-update-rule.service; do",
     "for u in tgos-bootentries.service tgos-bootentries-finalize.service tgos-mok-check.service tgos-update-rule.service tgos-verity-migrate.service; do"),
    (BUILD, "timer not linked", "ln -sfn ../tgos-verity-migrate.timer /usr/lib/systemd/system/timers.target.wants/tgos-verity-migrate.timer\n", ""),
]
caught = 0
for rel, name, old, *new in FAULTS:
    new = new[0] if new else None
    path = ROOT / rel
    orig = path.read_text()
    changed = orig
    for o, n in (old if isinstance(old, list) else [(old, new)]):
        assert changed.count(o) == 1, (name, o)
        changed = changed.replace(o, n)
    try:
        path.write_text(changed)
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                            "tests/test_verity_migrate.py"], cwd=ROOT,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
