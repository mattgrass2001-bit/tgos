#!/usr/bin/python3 -I
"""Where the kernel's sources ask for a module by its own name (E-482). `blacklist` lines stop requests by an alias, not these.

    by-name.py SOURCE       SOURCE: the folder of an unpacked linux-7.3.9.tar.xz (net, fs, crypto, kernel, security and drivers/net were read)
A name with a % is made up when the kernel runs; those are printed too when nothing stands before the first %."""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
for path in sorted(root.rglob("*.c")):
    for call in re.finditer(r"\brequest_module(?:_nowait)?\s*\(([^;]*?)\);", path.read_text(errors="replace"), re.S):
        name = re.search(r'"([^"]*)"', call[1])
        if name and re.fullmatch(r"[a-z0-9_-]+|%.*", name[1]):
            print(name[1], path.relative_to(root))
