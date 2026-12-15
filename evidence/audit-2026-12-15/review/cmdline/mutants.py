"""Plant faults in a scratch copy of the review tree's src/ and see whether tests/test_audit_cmdline.py catches them.
Run: python3 evidence/audit-2026-12-15/review/cmdline/mutants.py  (uses the repository root read-only)."""
import shutil, subprocess, sys
from pathlib import Path

REVIEW = Path(".").resolve()
BASE = Path("evidence/audit-2026-12-15/review/cmdline/mut")
F = "src/tgos/policy/cmdline.py"

MUTANTS = {
    "M1 systemd: only \" quotes (drop ')": ('            elif c in "\'\\"":\n                quote = c', '            elif c in "\\"":\n                quote = c'),
    "M2 kmod: no put-back of the leading quote": ("                if quote_start >= 0 and state == VALUE:", "                if False:"),
    "M3 kmod_tokens: only the first parameter of an option text": ("            for param, value in parse_args(text)[0]:", "            for param, value in parse_args(text)[0][:1]:"),
    "M4 module options: alias rule removed": ("            elif rule not in K6_ADVISORY:\n                out.gating.append(f\"{word} ({where}): {why} - {alias.format(rmod)}\")", "            elif False:\n                pass"),
    "M5 userspace_findings: 'judged' skip removed (duplicates)": ("        if k in _USERSPACE and (k, v) not in judged and", "        if k in _USERSPACE and"),
    "M6 userspace_tokens: names not normalised ('-' != '_')": ("                key = (_normalise_key(name), value)", "                key = (name, value)"),
    "M7 module options: kgdb alias branch removed": ("        elif _kgdb_param(param) and not _kgdb_param(key):", "        elif False:"),
    "M8 module options: virtio_mmio only for its own module": ("        if param == \"device\" and v and _VIRTIO_MMIO.match(v) and (module != \"virtio_mmio\" or not own):", "        if param == \"device\" and v and _VIRTIO_MMIO.match(v) and module == \"virtio_mmio\" and not own:"),
    "M9 userspace_findings: value None passed to the predicate": ("DANGEROUS[k][0](\"\" if v is None else v):\n            out.append(f\"{word} (in", "DANGEROUS[k][0](v):\n            out.append(f\"{word} (in"),
    "M10 kmod: underscores() not applied to the module name": ("                name = _kmod_underscores(module)\n", "                name = module if _kmod_underscores(module) is not None else None\n"),
    "M11 unit_control_params: user-space words not read": ("    tokens += [(k, v, word) for k, v, word, _ in cmd.userspace_tokens]\n", ""),
    "M12 userspace readings: shell reading dropped": (", (\"shell\", split(shell_split(line))))", ")"),
    "M13 kmod: a quoted space in the value ends the option": ("                if state != VALUE:\n                    state = IGNORE                        # a quoted space outside the value\n                continue", "                if state != VALUE:\n                    state = IGNORE                        # a quoted space outside the value\n                    continue"),
    "M14 module options: advisory kept out of K-6": ("    out.advisory += modules.advisory\n", ""),
    "M15 dracut reading: stops at '--'": ("        param, val, pos = next_arg(line, pos, C_SPACE)\n        out.append((param, val))", "        param, val, pos = next_arg(line, pos, C_SPACE)\n        if param == '--' and val is None:\n            break\n        out.append((param, val))"),
    "M16 module options: 'own' ignores the value (any kernel occurrence of the name)": ("        own = (key, v) in kernel\n", "        own = any(k == key for k, _ in kernel)\n"),
}


def run(name, old, new):
    d = BASE / ("m" + name.split()[0][1:])
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(REVIEW / "src", d / "src")
    (d / "data").symlink_to(REVIEW / "data")
    p = d / F
    text = p.read_text()
    assert text.count(old) == 1, (name, text.count(old))
    p.write_text(text.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_audit_cmdline.py"],
                       cwd=REVIEW, env={"PYTHONPATH": str(d / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1]
    failed = [l.split(" - ")[0].replace("FAILED tests/test_audit_cmdline.py::", "") for l in r.stdout.splitlines() if l.startswith("FAILED")]
    print(f"{name}\n    {'CAUGHT' if r.returncode else 'NOT CAUGHT'}: {last}")
    for f in failed[:3]:
        print("      ", f)


for name, (old, new) in MUTANTS.items():
    run(name, old, new)
