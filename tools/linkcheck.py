"""Relative links in the project's Markdown files: does the file exist, and for a link into a .md file, the heading anchor?

usage: python -I tools/linkcheck.py ROOT FILE...      e.g.  python -I tools/linkcheck.py . README.md DEVELOPMENT.md docs/*.md evidence/README.md
Links inside code blocks or `inline code` and links with a scheme (https:, mailto:) are not checked. Prints each broken link and "N broken links".
Exit status: 0 when nothing is broken, 1 when a link is broken or a named file cannot be read, 2 without a ROOT or a FILE (KI-43, E-221).
A link that starts with / is taken from ROOT, as GitHub does. Not checked: reference-style links ("[r]: x.md"), links in angle brackets or with
spaces, query strings and %-encoded paths (reported as missing); anchors are compared as GitHub writes them, lower case.
"""
import pathlib
import re
import sys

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


def main(argv: list[str]) -> int:
    if len(argv) < 3:                                              # a glob that found nothing must not pass in silence
        print(__doc__.strip(), file=sys.stderr)
        return 2
    root = pathlib.Path(argv[1]).resolve()
    bad = 0
    for name in argv[2:]:
        f = (root / name).resolve()
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            print(f"{name}: cannot be read ({e.strerror})")
            bad += 1
            continue
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        text = re.sub(r"(`+)[^\n]*?\1", "", text)                    # inline code, which GitHub does not turn into links either
        for target in LINK.findall(text):
            if re.match(r"^[a-z]+:", target) or target.startswith("mailto:"):
                continue
            path, _, frag = target.partition("#")
            dest = f if not path else (root / path.lstrip("/")).resolve() if path.startswith("/") else (f.parent / path).resolve()
            if not dest.exists():
                print(f"{name}: missing file {target}")
                bad += 1
            elif frag and dest.suffix == ".md" and frag not in anchors(dest):
                print(f"{name}: missing anchor {target}")
                bad += 1
    print(f"{bad} broken links")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
