"""Round 4b bootpath: is every new rule load-bearing? Each mutation undoes one rule in a private copy of the tree
(/srv/tgos-lab/r4b-bootpath/mut, made by mktree.sh: the pre-round-4b snapshot plus this engineer's files) and runs the boot-path
tests; a mutation that no test notices is reported as SURVIVED. usage (tgos-lab): python3 -B mutations.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = Path("/srv/tgos-lab/r4b-bootpath/mut")
TESTS = ["tests/test_bootpath_r4b.py", "tests/test_bootpath_r4.py", "tests/test_boot_path.py", "tests/test_bootpath_anchor.py",
         "tests/test_ima_seal.py", "tests/test_image_runtime.py"]
M, W, I, R, T = ("src/tgos/policy/measured.py", "src/tgos/policy/wellknown.py", "src/tgos/eventlog/ima.py", "tools/refvalues.py",
                 "tests/test_image_runtime.py")
MUTATIONS = [
    ("M1: MokPolicy with any digest", M, "        elif value is None:\n", "        elif False:\n"),
    ("M1: undefined policy bits accepted", M, "for v in range(256) if not v & ~MOK_POLICY_REQUIRE_NX}", "for v in range(256)}"),
    ("M1: MokPolicy from any shim build", M, '        elif not build.logs_after("MokListTrusted", MOK_POLICY):\n', "        elif False:\n"),
    ("M1: MokPolicy without an allowlisted shim", M, "        build = _first_shim_build(mb, shims)\n",
     "        build = _first_shim_build(mb, shims) or default_shim_allowlist().match('9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f')\n"),
    ("M1: not the order, only the presence in pcr14_log", W, "log.index(later) == log.index(earlier) + 1", "True"),
    ("M1: MokSBState only by its PCR 14 label (not PCR 7)", M,
     '    sbstate7 = next((a for a in mb.authorities if a.variable == "MokSBState"), None)\n', "    sbstate7 = None\n"),
    ("M1: MokPolicy never accepted (pre-round-4b)", M, "    if trusted and pos < len(seq) and labels[pos] == MOK_POLICY:\n",
     "    if False:\n"),
    ("M1: any number of MokPolicy events", M, "        pos += 1\n    for ev, label in zip(seq[pos:], labels[pos:]):\n",
     "        pos += 1\n        while pos < len(seq) and labels[pos] == MOK_POLICY:\n            pos += 1\n"
     "    for ev, label in zip(seq[pos:], labels[pos:]):\n"),
    ("M1: MokPolicy in place of MokListTrusted accepted", M, "        if label == MOK_POLICY and name == \"MokListTrusted\":\n            mb.anomalies.append(\n",
     "        if label == MOK_POLICY and name == \"MokListTrusted\":\n            mb.notes.append(\n"),
    ("M1: no remediation for a rejected MokPolicy", M, "    if P_MOKPOLICY in p:\n        return _R_MOKPOLICY\n", ""),
    ("M1: loader accepts malformed pcr14_log", W, "        raise ValueError(f\"{path}: {shim} 'pcr14_log' is not a list of distinct MOK variable names\")\n",
     "        return tuple(map(str, listed))\n"),
    ("M1: loader accepts two orders for one build", W, "            if b.pcr14_log and cur.pcr14_log and b.pcr14_log != cur.pcr14_log:\n",
     "            if False:\n"),
    ("M1: verify does not re-read the binary's table", R, '                    elif "pcr14_log" in e:', '                    elif False and "pcr14_log" in e:'),
    ("M1: the tool reads the flags of the wrong member", R, "152: (120, 128)}", "152: (112, 128)}"),
    ("DV-R02: ecdh_init unknown again", M, '    "ecdh_init": "registers', '    "ecdh_init_x": "registers'),
    ("DV-R02: crypto_sha256_mod_init unknown again", M, '    "crypto_sha256_mod_init": "registers', '    "crypto_sha256_mod_init_x": "registers'),
    ("DV-R02: cryptomgr_init unknown again", M, '    "cryptomgr_init": "runs', '    "cryptomgr_init_x": "runs'),
    ("DV-R02: printk_late_init unknown again", M, '    "printk_late_init": "registers', '    "printk_late_init_x": "registers'),
    ("DV-R02: ir_dev_scope_init unknown again", M, '    "ir_dev_scope_init": "Intel', '    "ir_dev_scope_init_x": "Intel'),
    ("DV-R02: init_trampolines unknown again", M, '    "init_trampolines": "BPF', '    "init_trampolines_x": "BPF'),
    ("DV-R02: no separate list of security-relevant findings", M, "                out.security_initcalls.append(finding)\n", ""),
    ("DV-R02: nothing but IMA/TPM names reported in a mixed list", M, "            if security:\n", "            if security and not (ima_hit or tpm_hit or dep_hit):\n"),
    ("DV-R02: a sysctl without its registrar", M, '    "kernel.dmesg_restrict": ("printk_late_init",),\n', ""),
    ("DV-R02: the finding does not name the lost sysctl", M, "                        for x in sysctls[s][:_SHOWN + 1]]\n",
     "                        for x in []]\n"),
    ("DV-R02: the CVE-2026-31431 mitigations fail again", M,
     '                                "algif_aead_init", "af_alg_init", "crypto_authenc_esn_module_init"})', "})"),
    ("DV-R02: an over-long line is judged in full", M, "        if left < 0:\n", "        if False:\n"),
    ("DV-R02: every name is spelled out", M, "for n in items[:_SHOWN])\n", "for n in items)\n"),
    ("IMA mem: instance dict again", I, "@dataclass(slots=True)\nclass ImaEntry:", "@dataclass\nclass ImaEntry:"),
    ("IMA mem: one template string per entry again", I, "        template = names.setdefault(template, template)\n", ""),
    ("IMA mem: fields of a legacy entry split like the others", I, "return list(self.legacy) if self.legacy is not None else _split_fields(",
     "return _split_fields("),
    ("DS-2: the suite's loader writes bytecode", T, "    sys.dont_write_bytecode = True\n", "    pass\n"),
]


def suite() -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--tb=no", *TESTS], cwd=TREE,
                       env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    failed = next((line.split("::", 1)[1].split(" - ")[0] for line in lines if line.startswith(("FAILED", "ERROR")) and "::" in line),
                  next((line for line in lines if line.startswith("ERROR")), ""))
    return r.returncode, failed or (lines[-1] if lines else r.stderr[-200:])


def main() -> None:
    subprocess.run(["bash", str(HERE / "mktree.sh"), str(TREE)], check=True, stdout=subprocess.DEVNULL)
    rc, tail = suite()
    print(f"unmutated: rc={rc} {tail}", flush=True)
    assert rc == 0
    survived = 0
    for name, rel, old, new in MUTATIONS:
        path = TREE / rel
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == 1, (name, text.count(old))
        path.write_text(text.replace(old, new), encoding="utf-8")
        rc, tail = suite()
        path.write_text(text, encoding="utf-8")
        survived += rc == 0
        print(f"{'SURVIVED' if rc == 0 else 'killed  '} {name}: {tail[:150]}", flush=True)
    print(f"{len(MUTATIONS)} mutations, {survived} survived")


if __name__ == "__main__":
    main()
