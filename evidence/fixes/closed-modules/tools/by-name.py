#!/usr/bin/python3 -I
"""Where the kernel's sources ask for a module by its own name (E-482). `blacklist` lines stop requests by an alias, not these.

    by-name.py SOURCE       SOURCE: the folder of an unpacked linux-7.3.9.tar.xz
Every call of request_module, request_module_nowait, try_then_request_module and nft_request_module is printed with its text, but for a text whose fixed beginning only aliases have
(net-pf-, rtnl-link-, crypto-, ...). `?` stands for a call without a text of its own: the name comes from a table or a variable."""
import importlib.util
import re
import sys
from pathlib import Path

ALIASES = re.compile(r"[a-z0-9]+(?:[-_:.][a-z0-9]+)*[-:](?=%)|[a-z]+-[a-z]+-|pci:|usb:|i2c:|sdio:|snd-|cpufreq_|crypto-")
root = Path(sys.argv[1])
lines = set()
for path in sorted(root.rglob("*.c")):
    for call in re.finditer(r"^[^\n\"*]*\b\w*request_module(?:_nowait)?\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)", path.read_text(errors="replace"), re.M):
        if call[0].lstrip().startswith(("extern", "int ", "#define")):
            continue
        name = re.search(r'"([^"]*)"', call[1])
        if not (name and ALIASES.match(name[1])):
            lines.add(f"{name[1] if name else '?'} {path.relative_to(root)}")
print(*sorted(lines), sep="\n")

spec = importlib.util.spec_from_file_location("check", Path(__file__).resolve().parents[4] / "image/build/modules-check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
print("\nof these, the ones that can be the name of a module that TGOS closes:")
for line in sorted(lines):
    pattern = re.sub(r"%[-0-9.]*[a-zA-Z]", "[A-Za-z0-9_]+", line.split()[0].replace("-", "_"))
    fits = [m for m in check.CLOSED if re.fullmatch(pattern, m)] if line[0] != "?" else []
    if fits:
        print(line, ":", "any of them" if len(fits) == len(check.CLOSED) else " ".join(fits))
