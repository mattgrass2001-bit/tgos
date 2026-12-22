"""Planted faults for E-253 (KI-150, D-125): copy src/, tools/, tests/, data/ and image/ to a temp dir (evidence/, lab/
and release/ linked), apply one fault (one or more edits), run the tests of this change there. A fault is caught when
the run fails (or hangs past the time limit). Usage: python3 planted_faults.py REPO [PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
BF = "src/tgos/policy/bootfiles.py"
CK = "src/tgos/policy/checks.py"
TESTS = ["tests/test_k10_root_without_initrd.py", "tests/test_audit4_boot.py", "tests/test_k10_initrd_command.py",
         "tests/test_boot_files.py"]
FAULTS = [
    ("K-10 passes no command line", [(CK, "mb.kernel_image if on_path else None, kernel_cmdline=cmd)",
                                      "mb.kernel_image if on_path else None)")]),
    ("bypass problems not judged", [(BF, '                or ("; ".join(initrd_bypass_problems(kernel_cmdline)) if kernel_cmdline',
                                     '                or ("" if kernel_cmdline')]),
    ("missing root= allowed", [(BF, "    if not roots:\n        out.append(", "    if False:\n        out.append(")]),
    ("only the first root= judged", [(BF, "    bad = [r for r in roots if not r.startswith(ROOT_NEEDS_INITRD)]",
                                      "    bad = [r for r in roots[:1] if not r.startswith(ROOT_NEEDS_INITRD)]")]),
    ("only the last root= judged", [(BF, "    bad = [r for r in roots if not r.startswith(ROOT_NEEDS_INITRD)]",
                                     "    bad = [r for r in roots[-1:] if not r.startswith(ROOT_NEEDS_INITRD)]")]),
    ("unknown command line passes", [(BF, '''                or ("; ".join(initrd_bypass_problems(kernel_cmdline)) if kernel_cmdline is not None else
                    "the measured kernel command line''', '''                or ("; ".join(initrd_bypass_problems(kernel_cmdline)) if kernel_cmdline is not None else
                    "" and "the measured kernel command line''')]),
    ("PARTUUID= taken as initrd-only", [(BF, 'ROOT_NEEDS_INITRD = ("UUID=", "LABEL=")',
                                         'ROOT_NEEDS_INITRD = ("UUID=", "LABEL=", "PARTUUID=")')]),
    ("any root= prefix containing UUID accepted", [(BF, "if not r.startswith(ROOT_NEEDS_INITRD)]",
                                                    "if \"UUID=\" not in r and not r.startswith(ROOT_NEEDS_INITRD)]")]),
    ("root= compared without case", [(BF, "if not r.startswith(ROOT_NEEDS_INITRD)]",
                                      "if not r.upper().startswith(ROOT_NEEDS_INITRD)]")]),
    ("rootfstype not judged", [(BF, '    for v in cmd.all("rootfstype"):', '    for v in []:')]),
    ("tmpfs counted as a file system with a device", [(BF, 'ROOTFSTYPE_WITH_DEVICE = frozenset({"btrfs", "xfs", "ext4"})',
                                                       'ROOTFSTYPE_WITH_DEVICE = frozenset({"btrfs", "xfs", "ext4", "tmpfs"})')]),
    ("only the first rootfstype name judged", [(BF, '        names = v.split(",")', '        names = v.split(",")[:1]')]),
    ("empty rootfstype allowed", [(BF, "        odd = [n for n in names if n not in ROOTFSTYPE_WITH_DEVICE]",
                                   "        odd = [n for n in names if n and n not in ROOTFSTYPE_WITH_DEVICE]")]),
    ("initrdmem= allowed", [(BF, 'INITRD_FROM_MEMORY_WORDS = ("initrd", "initrdmem")', 'INITRD_FROM_MEMORY_WORDS = ("initrd",)')]),
    ("initrd= allowed", [(BF, 'INITRD_FROM_MEMORY_WORDS = ("initrd", "initrdmem")', 'INITRD_FROM_MEMORY_WORDS = ("initrdmem",)')]),
    ("initrd words read after -- too", [(BF, "    words = [k for k, _ in cmd.params if k in INITRD_FROM_MEMORY_WORDS]",
                                         "    words = [k for k, _ in cmd.params if k in INITRD_FROM_MEMORY_WORDS] + "
                                         "[w.split('=')[0] for w in cmd.init_args if w.split('=')[0] in INITRD_FROM_MEMORY_WORDS]")]),
    ("root read after -- too", [(BF, '    roots = cmd.all("root")',
                                 '    roots = cmd.all("root") + [w[5:] for w in cmd.init_args if w.startswith("root=")]')]),
    ("bare initrd word allowed", [(BF, "    words = [k for k, _ in cmd.params if k in INITRD_FROM_MEMORY_WORDS]",
                                   "    words = [k for k, v in cmd.params if k in INITRD_FROM_MEMORY_WORDS and v is not None]")]),
]
FAULTS.insert(0, ("control: no fault (must pass)", [(BF, 'ROOT_NEEDS_INITRD = ("UUID=", "LABEL=")', 'ROOT_NEEDS_INITRD = ("UUID=", "LABEL=")')]))
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = planted = 0
for name, edits in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests", "data", "image"):
            shutil.copytree(REPO / d, t / d, symlinks=True)
        for d in ("evidence", "lab", "release"):
            os.symlink(REPO / d, t / d)
        stale = False
        for rel, old, new in edits:
            f = t / rel
            text = f.read_text()
            if text.count(old) != 1:
                print(f"STALE  {name}: pattern found {text.count(old)} times in {rel}", flush=True); stale = True; break
            f.write_text(text.replace(old, new))
        if stale:
            continue
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS,
                                "--deselect", "tests/test_boot_files.py::test_the_verifier_reads_its_own_list"],
                               cwd=t, env=env, capture_output=True, text=True, timeout=600)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (hung past 600 s)"
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        if name.startswith("control"):
            print(("CONTROL FAILED " if ok else "CONTROL PASSED ") + name + (f"  ({last[0][:110]})" if last else ""),
                  flush=True)
            continue
        planted += 1
        caught += ok
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:130]})" if last else ""), flush=True)
print(f"{caught}/{planted} planted faults caught")
