"""Planted faults for E-268 (the image build reads its initramfs back): each must make the tests fail.
Run from the repository's root: PYTHONDONTWRITEBYTECODE=1 python3 evidence/fixes/initramfs-contents/tools/planted_faults.py ."""
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
M = "src/tgos/policy/initramfs.py"
B = "image/build/build.sh"
FAULTS = [
    (M, "bytes not compared", "        elif e.data != (module / src).read_bytes():", "        elif False:"),
    (M, "mode not compared", "        elif mode is not None and e.mode & 0o7777 != mode:", "        elif False:"),
    (M, "a link taken for a file", '        elif e.kind != "file":\n            problems.append(f"/{path} is a {e.kind}',
     '        elif e.kind == "dir":\n            problems.append(f"/{path} is a {e.kind}'),
    (M, "a too large file taken as read", "        elif e.data is None:\n            problems.append(f\"/{path} is larger",
     "        elif False:\n            problems.append(f\"/{path} is larger"),
    (M, "any start link counts", "real is None or real.rsplit(\"/\", 1)[-1] != unit\n                    or entries.get(real) is None):",
     "real is None):"),
    (M, "start links not checked", "            problems.append(p)\n    for prog in PROGRAMS + BASE_PROGRAMS:", "            pass\n    for prog in PROGRAMS + BASE_PROGRAMS:"),
    (M, "the lowest start link wins", "    for d in _UNIT_DIRS:\n        name = f\"{d}/{target}.wants/{unit}\"",
     "    for d in reversed(_UNIT_DIRS):\n        name = f\"{d}/{target}.wants/{unit}\""),
    (M, "programs not checked", '            problems.append(f"the program {prog} is missing")', "            pass"),
    (M, "a directory taken for a program", '    return real is not None and entries.get(real) is not None and entries[real].kind == "file"',
     '    return real is not None and entries.get(real) is not None'),
    (M, "links not followed", "            todo = [x for x in target.split(\"/\") if x not in (\"\", \".\")] + todo\n            continue",
     "            done.append(part)\n            continue"),
    (M, "interpreters not checked", '                problems.append(f"/{path} starts with {interp}, which is missing")', "                pass"),
    (M, "/etc prepare-root.conf allowed", "        if path in entries:\n            problems.append(f\"/{path} is there",
     "        if False:\n            problems.append(f\"/{path} is there"),
    (M, "the first setting wins", "            found.update(hit)", "            [found.setdefault(k, v) for k, v in hit]"),
    (M, "usr/lib wins over /etc", "    order += [next(f\"{d}/{name}\" for d in _CONF_DIRS if",
     "    order += [next(f\"{d}/{name}\" for d in reversed(_CONF_DIRS) if"),
    (M, "settings of any section", '        if section != "Manager" or "=" not in s:', '        if "=" not in s:'),
    (M, "the main file read last", "    order = [p for p in _MAIN_CONF if p in entries][:1]\n", "    order = []\n"),
    (M, "the main file only in usr/lib", '_MAIN_CONF = ("etc/systemd/system.conf", "run/systemd/system.conf", "usr/local/lib/systemd/system.conf",\n              "usr/lib/systemd/system.conf")',
     '_MAIN_CONF = ("etc/systemd/system.conf", "usr/lib/systemd/system.conf")'),
    (M, "an unreadable conf file passes", "            problems.append(f\"/{path} leads to {(", "            0 and problems.append(f\"/{path} leads to {("),
    (M, "CrashReboot not read", '        elif k == "CrashReboot" and', '        elif k == "-" and'),
    (M, "CrashShell spellings refused", '        elif k == "CrashShell" and low in _TRUE + _FALSE:\n            out.append(("CrashShell", "no" if low in _FALSE else "yes"))',
     '        elif k == "CrashShell" and low in ("yes", "no"):\n            out.append(("CrashShell", low))'),
    (M, "CrashAction case ignored", '        if k == "CrashAction" and v in _CRASH_ACTIONS + ("",):', '        if k == "CrashAction" and v.lower() in _CRASH_ACTIONS + ("",):'),
    (M, "empty CrashAction ignored", '            out.append(("CrashAction", v or "freeze"))', '            v and out.append(("CrashAction", v))'),
    (M, "continued lines not joined", "        if escaped:                                          # a line that ends",
     "        if False:                                          # a line that ends"),
    (M, "unit replacements allowed", '                problems.append(f"/{d}/{unit} replaces the unit {unit}")', "                pass"),
    (M, "drop-ins allowed", '                problems.append(f"/{n} changes the unit {unit}")', "                pass"),
    (M, "base units not protected", "    for unit in ours + list(BASE_UNITS) + list(TARGETS):", "    for unit in ours + list(TARGETS):"),
    (M, "base units not required", "        if unit not in ours:\n            e = entries.get", "        if False:\n            e = entries.get"),
    (M, "base start links not required", "    for target, unit in WANTS + BASE_WANTS:", "    for target, unit in WANTS:"),
    (M, "prefix drop-ins allowed", "for k in range(1, len(pieces))]", "for k in range(0)]"),
    (M, "type drop-ins allowed", ' + [f"{suffix}.d"])', ")"),
    (M, "aliases not read", "for name in [unit, *aliases.get(unit, ())]", "for name in [unit]"),
    (M, "only the old four unit directories", '_UNIT_DIRS = ("etc/systemd/system.control", "run/systemd/system.control", "run/systemd/transient",\n              "run/systemd/generator.early", "etc/systemd/system", "etc/systemd/system.attached", "run/systemd/system",\n              "run/systemd/system.attached", "run/systemd/generator", "usr/local/lib/systemd/system", UNITS,\n              "run/systemd/generator.late")',
     '_UNIT_DIRS = ("etc/systemd/system", "run/systemd/system", "usr/local/lib/systemd/system", UNITS)'),
    (M, "hard links not shared", "            for other in [*linked, name]:", "            for other in [name]:"),
    (M, "hard links without bytes forgotten", "            for lmode, names in links.values():", "            for lmode, names in []:"),
    (M, "a later part does not replace", "        else:\n            entries[name] = Entry(mode, data)",
     "        elif name not in entries:\n            entries[name] = Entry(mode, data)"),
    (M, "only the first part read", '                parts.append("plain")\n                continue', '                parts.append("plain")\n                return entries, parts'),
    (M, "no entry limit", "        if len(entries) > MAX_ENTRIES:", "        if False:"),
    (M, "zstd's position not set", "    os.lseek(f.fileno(), f.tell(), os.SEEK_SET)\n", ""),
    (M, "a part not read to its end", "                while chunk := stream.read(1 << 20):", "                while False:"),
    (M, "a second archive in the compressed part allowed", '                    if chunk.strip(b"\\0"):\n                        raise ValueError(f"the {kind} part holds',
     '                    if False:\n                        raise ValueError(f"the {kind} part holds'),
    (M, "base programs not required", "    for prog in PROGRAMS + BASE_PROGRAMS:\n        if not any(", "    for prog in PROGRAMS:\n        if not any("),
    (M, "a program the scripts run left out", 'BASE_PROGRAMS = ("mkdir", "cat", "mv")', 'BASE_PROGRAMS = ("mkdir", "cat")'),
    (M, "zstd's exit status ignored", "        if proc.wait() != 0:", "        if proc.wait() != 0 and False:"),
    (M, "070702 refused", '_NEWC = (b"070701", b"070702")', '_NEWC = (b"070701",)'),
    (M, "header digits not checked", "            raise ValueError(f\"a cpio header at byte {pos} is not hexadecimal\") from None",
     "            fields = [0] * 13"),
    (M, "a short skip taken as whole", "        if not chunk:\n            raise ValueError(f\"the archive ends inside {what}\")\n        n -= len(chunk)",
     "        if not chunk:\n            return\n        n -= len(chunk)"),
    (M, "a file of the module left out of the list", '    **{f"usr/libexec/tgos-{n}": (f"tgos-{n}.sh", 0o755) for n in _SCRIPTS},',
     '    **{f"usr/libexec/tgos-{n}": (f"tgos-{n}.sh", 0o755) for n in _SCRIPTS[:-1]},'),
    # second review (review2/REPORT.md)
    (M, "linked directories allowed", '            problems.append(f"/{n} is a link to', '            0 and problems.append(f"/{n} is a link to'),
    (M, "a continued last line dropped", '.splitlines() + [""]:', ".splitlines():"),
    (M, "a byte-order mark kept", 'text.removeprefix("\\ufeff")', "text"),
    (M, "a masked configuration file allowed", '            problems.append(f"/{path} leads to /dev/null', '            0 and problems.append(f"/{path} leads to /dev/null'),
    (M, "an empty base unit allowed", ' or e.data == b"":', ":"),
    (M, "a file taken for a start link", 'if (entries[name].kind != "link" or real is None', "if (real is None"),
    (M, "targets not protected", " + list(BASE_UNITS) + list(TARGETS):", " + list(BASE_UNITS):"),
    (M, "data after the compressed part allowed", '                    if chunk.strip(b"\\0"):\n                        raise ValueError(f"the file holds more',
     '                    if False:\n                        raise ValueError(f"the file holds more'),
    (M, "a second stream of the same kind not read", "            if not self.tail.startswith(_MAGIC[self.kind]):\n                return b\"\"",
     "            if True:\n                return b\"\""),
    (M, "the bytes after the stream's end dropped", "        first = self.tail if self.moved else", "        first = b\"\" if self.moved else b\"\" if 1 else"),
    (B, "the build goes on after a problem", 'sys.exit(1 if problems else 0)\nPY\nthen', "sys.exit(0)\nPY\nthen"),
    (B, "the gate not run", "if ! python3 -I -B - \"$(tail -n 1 \"$REPORT_DIR/initramfs-tgos.txt\" | awk '{print $2}')\" <<'PY'",
     "if false && python3 -I -B - \"$(tail -n 1 \"$REPORT_DIR/initramfs-tgos.txt\" | awk '{print $2}')\" <<'PY'"),
    (B, "the gate judges the module with no files", 'problems = initramfs.pin_problems(entries, Path("/") / initramfs.MODULE)',
     'problems = initramfs.pin_problems(entries, Path("/") / initramfs.MODULE)[:0]'),
]
TESTS = ["tests/test_initramfs_contents.py"]
signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))   # put the file back when stopped
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, (name, orig.count(old))
    path.write_text(orig.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
                           cwd=ROOT, capture_output=True, text=True, timeout=180,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin:/usr/local/bin"})
        failed = [ln for ln in r.stdout.splitlines() if ln.startswith("FAILED")]
    except subprocess.TimeoutExpired:                  # a test that never ends fails too
        r, failed = subprocess.CompletedProcess([], 1), ["FAILED (the tests did not end within 180 s)"]
    finally:
        path.write_text(orig)
    ok = r.returncode != 0 and failed
    caught += bool(ok)
    print(("CAUGHT: " if ok else "MISSED: ") + name + ("  " + failed[0][:150] if failed else ""))
print(f"{caught}/{len(FAULTS)} planted faults caught")
sys.exit(0 if caught == len(FAULTS) else 1)
