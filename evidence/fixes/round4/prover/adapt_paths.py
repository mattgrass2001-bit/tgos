"""Copy round-2/round-3 repro scripts into evidence/fixes/round4/prover/<dest>/ and point them at the CURRENT repo.

Only the old repository prefix (the frozen copy under scratch-workspaces/.../scratch-2026-12-01-ca6569) is replaced:
WSL form -> /srv/tgos-lab/repo, Windows form -> C:\\Users\\user\\Claude Code\\Trusted Gaming Linux. Python string
literals that split the old path over two lines are joined. Nothing else is changed; every replacement is counted and
printed, and any file that still mentions the old prefix afterwards is reported (exit 1).

usage (inside tgos-lab): python3 adapt_paths.py <dest-subdir> <source file>...
"""
import re
import sys
from pathlib import Path

OLD_TAIL = "a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569"
WSL_OLD = "/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/" + OLD_TAIL
WIN_OLD = ("C:\\Users\\user\\AppData\\Roaming\\Claude\\scratch-workspaces\\"
           + OLD_TAIL.replace("/", "\\"))
WSL_NEW = "/srv/tgos-lab/repo"
WIN_NEW = "C:\\Users\\user\\Claude Code\\Trusted Gaming Linux"
# a Python literal split in two: "/mnt/c/.../a04c04b0-...-fbfb817b1c47/"  "9c46e2ad-.../scratch-2026-12-01-ca6569"
SPLIT = re.compile(r'"/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-'
                   r'fbfb817b1c47/"\s*"9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569')

HERE = Path(__file__).resolve().parent


def main() -> int:
    dest = HERE / sys.argv[1]
    dest.mkdir(parents=True, exist_ok=True)
    bad = 0
    for src in sys.argv[2:]:
        s = Path(src)
        text = s.read_text(encoding="utf-8", errors="surrogateescape")
        text, n1 = SPLIT.subn('"' + WSL_NEW, text)
        n2 = text.count(WSL_OLD)
        text = text.replace(WSL_OLD, WSL_NEW)
        n3 = text.count(WIN_OLD) + text.count(WIN_OLD.replace("\\", "\\\\"))
        text = text.replace(WIN_OLD.replace("\\", "\\\\"), WIN_NEW.replace("\\", "\\\\")).replace(WIN_OLD, WIN_NEW)
        out = dest / s.name
        out.write_text(text, encoding="utf-8", errors="surrogateescape")
        left = "scratch-2026-12-01-ca6569" in text
        bad += left
        print(f"{s} -> {out.relative_to(HERE.parents[3])}: split={n1} wsl={n2} win={n3}"
              + ("  STILL MENTIONS THE OLD PREFIX" if left else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
