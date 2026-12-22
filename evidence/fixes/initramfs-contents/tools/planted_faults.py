"""Planted faults for E-268 (the image build reads its initramfs back): each must make the tests fail.
Run from the repository's root: PYTHONDONTWRITEBYTECODE=1 python3 evidence/fixes/initramfs-contents/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
M = "src/tgos/policy/initramfs.py"
B = "image/build/build.sh"
FAULTS = [
    (M, "bytes not compared", "        elif e.data != (module / src).read_bytes():", "        elif False:"),
    (M, "mode not compared", "        elif mode is not None and e.mode & 0o7777 != mode:", "        elif False:"),
    (M, "a link taken for a file", '        elif e.kind != "file":\n', '        elif e.kind == "dir":\n'),
    (M, "a too large file taken as read", "        elif e.data is None:\n            problems.append(f\"/{path} is larger",
     "        elif False:\n            problems.append(f\"/{path} is larger"),
    (M, "any start link counts", '                and entries[n].data.decode("utf-8", "replace").rsplit("/", 1)[-1] == unit]', "]"),
    (M, "start links not checked", "        if not good:\n            problems.append(f\"no link", "        if False:\n            problems.append(f\"no link"),
    (M, "programs not checked", '            problems.append(f"the program {prog} is missing")', "            pass"),
    (M, "/etc prepare-root.conf allowed", "        if path in entries:\n            problems.append(f\"/{path} is there",
     "        if False:\n            problems.append(f\"/{path} is there"),
    (M, "the first setting wins", "            found.update(hit)", "            [found.setdefault(k, v) for k, v in hit.items()]"),
    (M, "usr/lib wins over /etc", "    for d in dirs:\n        e = entries.get", "    for d in reversed(dirs):\n        e = entries.get"),
    (M, "settings of any section", '        elif section == "Manager" and "=" in s:', '        elif "=" in s:'),
    (M, "the main file read last", "    if main:\n        order.append(main)", "    if False:\n        order.append(main)"),
    (M, "unit replacements allowed", '                problems.append(f"/{d}/{unit} replaces the module\'s unit")', "                pass"),
    (M, "drop-ins allowed", '                problems.append(f"/{n} changes the module\'s unit")', "                pass"),
    (M, "prefix drop-ins allowed", 'for k in range(1, stem.count("-") + 1)]', 'for k in range(0)]'),
    (M, "hard links not shared", "            for other in [*linked, name]:", "            for other in [name]:"),
    (M, "a later part does not replace", "        else:\n            entries[name] = Entry(mode, data)",
     "        elif name not in entries:\n            entries[name] = Entry(mode, data)"),
    (M, "only the first part read", '                parts.append("plain")\n                continue', '                parts.append("plain")\n                return entries, parts'),
    (M, "no entry limit", "        if len(entries) > MAX_ENTRIES:", "        if False:"),
    (M, "zstd's position not set", "            os.lseek(f.fileno(), f.tell(), os.SEEK_SET)\n", ""),
    (M, "header digits not checked", "            raise ValueError(f\"a cpio header at byte {pos} is not hexadecimal\") from None",
     "            fields = [0] * 13"),
    (M, "a file of the module left out of the list", '    **{f"usr/libexec/tgos-{n}": (f"tgos-{n}.sh", 0o755) for n in _SCRIPTS},',
     '    **{f"usr/libexec/tgos-{n}": (f"tgos-{n}.sh", 0o755) for n in _SCRIPTS[:-1]},'),
    (B, "the build goes on after a problem", 'sys.exit(1 if problems else 0)\nPY\nthen', "sys.exit(0)\nPY\nthen"),
    (B, "the gate not run", "if ! python3 -I -B - \"$(awk '{print $2}' \"$REPORT_DIR/initramfs-tgos.txt\")\" <<'PY'",
     "if false && python3 -I -B - \"$(awk '{print $2}' \"$REPORT_DIR/initramfs-tgos.txt\")\" <<'PY'"),
]
TESTS = ["tests/test_initramfs_contents.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, (name, orig.count(old))
    path.write_text(orig.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
                           cwd=ROOT, capture_output=True, text=True, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1",
                                                                          "PATH": "/usr/bin:/bin:/usr/local/bin"})
    finally:
        path.write_text(orig)
    failed = [ln for ln in r.stdout.splitlines() if ln.startswith("FAILED")]
    ok = r.returncode != 0 and failed
    caught += bool(ok)
    print(("CAUGHT: " if ok else "MISSED: ") + name + ("  " + failed[0][:150] if failed else ""))
print(f"{caught}/{len(FAULTS)} planted faults caught")
sys.exit(0 if caught == len(FAULTS) else 1)
