"""Relative links in the project's Markdown files: does the file exist, and for a link into a .md file, the heading anchor?

usage: python -I tools/linkcheck.py ROOT FILE...      e.g.  python -I tools/linkcheck.py . README.md DEVELOPMENT.md docs/*.md evidence/README.md
Links inside code blocks and links with a scheme (https:, mailto:) are not checked. Prints each broken link and "N broken links".
"""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1]).resolve()
LINK = re.compile(r"\]\(([^)\s]+)\)")


def slug(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[`*_]", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


def anchors(md: pathlib.Path) -> set[str]:
    out, seen = set(), {}
    for line in md.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^#{1,6}\s+(.*)$", line)
        if m:
            a = slug(m.group(1))
            n = seen.get(a, 0)
            seen[a] = n + 1
            out.add(a if n == 0 else f"{a}-{n}")
    return out


bad = 0
for name in sys.argv[2:]:
    f = (root / name).resolve()
    text = f.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    for target in LINK.findall(text):
        if re.match(r"^[a-z]+:", target) or target.startswith("mailto:"):
            continue
        path, _, frag = target.partition("#")
        dest = f if not path else (f.parent / path).resolve()
        if not dest.exists():
            print(f"{name}: missing file {target}")
            bad += 1
        elif frag and dest.suffix == ".md" and frag not in anchors(dest):
            print(f"{name}: missing anchor {target}")
            bad += 1
print(f"{bad} broken links")
