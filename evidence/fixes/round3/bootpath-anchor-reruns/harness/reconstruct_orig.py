"""Reconstruct the pre-round-3 measured.py from the current file by undoing my edits; verify against the prover's hash."""
import hashlib, re, sys
from pathlib import Path
REPO = Path("/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569")
OUT = Path("/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/r3anchor/orig")
s = (REPO / "src/tgos/policy/measured.py").read_text(encoding="utf-8")

def cut(a, b, keep_a=True):
    global s
    i = s.index(a); j = s.index(b, i)
    s = s[:i] + (a if keep_a else "") + s[j:]

# 1. docstring block + imports
i = s.index("\nBoot-path anchor (round 3"); j = s.index('"""\nfrom __future__', i)
s = s[:i] + s[j:]
s = s.replace("import hashlib\nimport json\nfrom dataclasses import dataclass, field\nfrom pathlib import Path\n",
              "import hashlib\nfrom dataclasses import dataclass, field\n")
# 2. Authority.index
s = re.sub(r"\n    index: int = 0         # event index: PCR 7 order[^\n]*", "", s)
# 3. _PCR4_BOOT_ATTEMPT
i = s.index("\n# The boot manager measures these around boot attempts"); j = s.index("\n# Event types each policy PCR", i)
s = s[:i] + s[j:]
# 4. GRUB_INITRD_LOADS, STUB_TAGS
s = s.replace('GRUB_INITRD_LOADS = {"initrd", "initrdefi", "initrd16"}\n', "")
i = s.index("\n# Linux EFI stub tagged events"); j = s.index("\n\n\n@dataclass\nclass MeasuredBoot", i)
s = s[:i] + s[j:]
# 5. MeasuredBoot fields
for f in ("    kernel_image: str = \"\"", "    initrd_images: list[str]", "    pcr9_foreign: list[str]"):
    i = s.index(f); j = s.index("\n", i)
    s = s[:i] + s[j + 1:]
# 6. authority indexes
s = s.replace('mb.authorities.append(Authority(variable="SbatLevel", raw_data=v.data, kind="sbat", index=ev.index))',
              'mb.authorities.append(Authority(variable="SbatLevel", raw_data=v.data, kind="sbat"))')
s = s.replace("                a = _cert_authority(v.name, v.data)\n                a.index = ev.index\n                mb.authorities.append(a)",
              "                mb.authorities.append(_cert_authority(v.name, v.data))")
# 7. PCR 9 foreign
s = s.replace("        elif ev.pcr == 9 and ev.type not in (tcg.EV_SEPARATOR, tcg.EV_NO_ACTION):\n            mb.pcr9_foreign.append(_pcr9_label(ev))\n", "")
# 8. _pcr4_applications
i = s.index('    """Every PCR 4 extension except the fixed action/separator digests, in TPM-bound order, whatever its logged type.')
j = s.index("    for ev in log.events:", i)
s = s[:i] + '    """Every PCR 4 extension except the fixed action/separator digests, in TPM-bound order, whatever its logged type."""\n' + s[j:]
i = s.index("        if digest in _PCR4_BENIGN:\n            action = _PCR4_BOOT_ATTEMPT.get(digest)")
j = s.index("            continue\n", i)
s = s[:i] + "        if digest in _PCR4_BENIGN:\n" + s[j:]
# 9. _pcr8_grammar
i = s.index("                mb.kernel_image = argv[0]"); j = s.index("        else:\n", i)
s = s[:i] + s[j:]
# 10. helpers
i = s.index("\n\ndef _initrd_files("); j = s.index("\n\ndef _pcr8_grammar(", i)
s = s[:i] + s[j:]
# 11. tail
i = s.index("\n\n# --- TGOS boot path: shim -> GRUB -> kernel (round 3)")
s = s[:i].rstrip("\n") + "\n"
h = hashlib.sha256(s.encode()).hexdigest()
(OUT / "measured.py").write_text(s, encoding="utf-8", newline="\n")
print("reconstructed sha256", h, "matches prover's 05c8d1cb:", h.startswith("05c8d1cb"))
