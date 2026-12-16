"""Planted faults for E-254 (the kernel build-option gate of D-125): copy src/, tools/, tests/, data/ and image/ to a temp
dir (evidence/, lab/ and release/ linked), apply one fault (one or more edits), run the tests of this change there. A fault
is caught when the run fails (or hangs past the time limit). Usage: python3 planted_faults_gate.py REPO [PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
BF = "src/tgos/policy/bootfiles.py"
TL = "tools/bootfiles.py"
TESTS = ["tests/test_kernel_config_gate.py", "tests/test_boot_files.py"]
FAULTS = [
    ("build gate does not read the config", [(BF, '        problems += [f"{image} {b[\'kernel_version\']}: {p}" for p in kernel_config_file_problems(config)]\n', "")]),
    ("built-in initramfs allowed", [(BF, '    "CONFIG_INITRAMFS_SOURCE": (\'""\', "no initramfs of its own: a built-in one runs its /init with no initrd file"),\n', "")]),
    ("required options may be missing", [(BF, "        if values.get(key) != want:", "        if key in values and values.get(key) != want:")]),
    ("x86-64 not required", [(BF, '    "CONFIG_X86_64": ("y", "an x86-64 kernel (D-125 follows the x86 kernel\'s code)"),\n', "")]),
    ("initrd support not required", [(BF, '    "CONFIG_BLK_DEV_INITRD": ("y", "initrd support (D-125 was shown for kernels that have it)"),\n', "")]),
    ("CMDLINE_BOOL not required off", [(BF, '    "CONFIG_CMDLINE_BOOL": "no kernel parameters of its own, which GRUB\'s measured command line would not show",\n', "")]),
    ("CMDLINE_BOOL may be missing", [(BF, "        if key not in off:", "        if key in values:")]),
    ("CONFIG_CMDLINE allowed", [(BF, '    "CONFIG_CMDLINE": "kernel parameters of its own",\n', "")]),
    ("CMDLINE_OVERRIDE allowed", [(BF, '    "CONFIG_CMDLINE_OVERRIDE": "kernel parameters of its own that replace the boot loader\'s",\n', "")]),
    ("embedded bootconfig allowed", [(BF, '    "CONFIG_BOOT_CONFIG_EMBED": "an embedded boot configuration, which adds kernel parameters",\n', ""),
                                     (BF, '    "CONFIG_BOOT_CONFIG_EMBED_FILE": "an embedded boot configuration, which adds kernel parameters",\n', "")]),
    ("embedded bootconfig may be unnamed (RG-2)", [(BF, '    if values.get("CONFIG_BOOT_CONFIG") == "y" and "CONFIG_BOOT_CONFIG_EMBED" not in off | values.keys():', '    if False:')]),
    ("an option named twice allowed", [(BF, "        if key in values or key in off:", "        if False:")]),
    ("only set options checked for twice", [(BF, "        if key in values or key in off:", "        if key in values:")]),
    ("lines split on LF only", [(BF, "    for line in text.splitlines():\n        m = _CONFIG_SET", "    for line in text.split(\"\\n\"):\n        m = _CONFIG_SET")]),
    ("missing config allowed", [(BF, '        return [f"no {path.name} next to vmlinuz, so nothing shows how the kernel was built (D-125)"]', "        return []")]),
    ("linked config followed", [(BF, "    if path.is_symlink():\n        return [f\"{path.name} is a symbolic link", "    if False:\n        return [f\"{path.name} is a symbolic link")]),
    ("oversized config read", [(BF, "KERNEL_CONFIG_LIMIT = 4 << 20", "KERNEL_CONFIG_LIMIT = 64 << 20")]),
    ("tool adds a refused kernel", [(TL, "    if refused:", "    if False:")]),
    ("tool read exits 0", [(TL, "            return 1 if _config_problems(found) else 0", "            return 0")]),
    ("tool reads no config from a root", [(TL, "        for b in found:\n            b[\"kernel_config_problems\"] = kernel_config_file_problems(", "        for b in found:\n            b[\"kernel_config_problems\"] = [] if True else kernel_config_file_problems(")]),
    ("registry: config never read", [(TL, '                            and parts[4] in ("vmlinuz", "initramfs.img", "config")):', '                            and parts[4] in ("vmlinuz", "initramfs.img")):')]),
    ("registry: missing config allowed", [(TL, 'config = found.get((kver, "config"), {"problems": ["no config', 'config = found.get((kver, "config"), {"problems": [] if True else ["no config')]),
    ("registry: oversized config read", [(TL, "                        elif member.size > KERNEL_CONFIG_LIMIT:", "                        elif False:")]),
    ("registry: linked config taken as missing-free", [(TL, '                            problems = [f"/{name} is no regular file in the layer; not read"]', "                            problems = []")]),
]
FAULTS.insert(0, ("control: no fault (must pass)", [(BF, "KERNEL_CONFIG_LIMIT = 4 << 20", "KERNEL_CONFIG_LIMIT = 4 << 20")]))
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
