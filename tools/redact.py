"""Replace the development PC's user names and network name in the project's text files before they are published.

usage: python -I tools/redact.py ROOT NETWORKNAME [--user NAME ...] [--names-file FILE] [--write]

Without --write it only counts what it would change. The user names are those given with --user (any number of times), or else
$USERNAME (Windows) or $USER (Linux), plus every name in the names file: by default ~/.config/tgos/redact-names, one name per line,
'#' starts a comment. tools/set-up-this-pc.sh writes there the user names of the PC the project came from (on 2026-12-10 the
project moved from Windows to TGOS, and the old notes carry the old name). The file stays outside the repository, so the names are
never published. A user name becomes "user" and the network name "lab-pc", ignoring case. Binary files are reported and never
changed, and so is a name in UTF-16 text (Windows PowerShell 5.1's `>` writes it; also the strings of a binary file), which a
byte-wise replacement cannot see. Archives are looked into, never changed (tools/archive_privacy.py). Links are reported and
never followed, and other files that are not regular (a FIFO) are not read. A printed path has the names replaced too. Exit
status: 1 if something was reported and not changed, 3 if only something could not be read, else 0. Folders .git, release, .pytest_cache and __pycache__ are skipped. Used on every new evidence folder before a commit.
"""
import argparse
import os
import pathlib
import re
import sys
import importlib.util

_spec = importlib.util.spec_from_file_location("archive_privacy", pathlib.Path(__file__).resolve().with_name("archive_privacy.py"))
archive_privacy = importlib.util.module_from_spec(_spec)
sys.modules["archive_privacy"] = archive_privacy  # dataclasses need the module registered
_spec.loader.exec_module(archive_privacy)

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("root", type=pathlib.Path)
ap.add_argument("host", help="the PC's network name (hostname)")
ap.add_argument("--user", action="append", default=[], help="a user name (again for more)")
ap.add_argument("--names-file", type=pathlib.Path, default=pathlib.Path.home() / ".config" / "tgos" / "redact-names",
                help="more user names, one per line (default ~/.config/tgos/redact-names)")
ap.add_argument("--write", action="store_true")
a = ap.parse_args()
users = a.user or [os.environ.get("USERNAME") or os.environ.get("USER") or ""]
if a.names_file.is_file():
    users += [ln.split("#", 1)[0].strip() for ln in a.names_file.read_text(encoding="utf-8").splitlines()]
users = sorted({u for u in users if u}, key=len, reverse=True)  # longer first, so a name inside another name does not cut it
short = [u for u in users if len(u) < 3]
if not users or short or len(a.host) < 3:
    raise SystemExit(f"need user names and a network name of at least 3 characters (a shorter one would match ordinary words): {short or 'no user name'}")
rx = [(re.compile(re.escape(u.encode()), re.I), b"user") for u in users] + [(re.compile(re.escape(a.host.encode()), re.I), b"lab-pc")]
SKIP = {".git", "release", ".pytest_cache", "__pycache__"}
rx_names = [(re.compile(re.escape(u), re.I), "user") for u in users] + [(re.compile(re.escape(a.host), re.I), "lab-pc")]


def shown(path) -> str:
    """A path as printed: with the names replaced, so the output never shows one (review AP-8)."""
    out = str(path)
    for r, to in rx_names:
        out = r.sub(to, out)
    return out


files = changed = hits = 0
arch_files = arch_hits = arch_unread = bin_hits = unread = 0
arch_rules = archive_privacy.Rules(names=[r for r, _ in rx])
where: dict[str, int] = {}
for d, sub, names in os.walk(a.root):
    sub[:] = [s for s in sub if s not in SKIP]
    for n in names:
        p = pathlib.Path(d, n)
        rel = shown(p.relative_to(a.root))
        files += 1
        if p.is_symlink():  # never followed: a link could lead out of ROOT, and --write would change the file there (AP-7)
            print("LINK, not followed:", rel)
            continue
        if not p.is_file():
            print("NOT A FILE, not read:", rel)
            continue
        if archive_privacy.kind_of_file(p):
            arch_files += 1
            res = archive_privacy.scan_archive(p, arch_rules, name=rel)
            for w, what in res.hits:
                print(f"ARCHIVE, not changed: {w}: {what}")
            for w, why in res.not_read:
                print(f"ARCHIVE, not read: {w}: {why}")
            arch_hits += len(res.hits)
            arch_unread += len(res.not_read)
            continue  # never rewritten: its bytes are compressed, a replacement would corrupt it
        try:
            data = p.read_bytes()
        except OSError as e:
            print(f"NOT READ: {rel} ({type(e).__name__})")
            unread += 1
            continue
        new, k = data, 0
        for r, to in rx:
            new, c = r.subn(to, new)
            k += c
        u16 = archive_privacy.utf16_text(data)
        if u16 and any(r.search(u16) for r, _ in rx):
            print("UTF-16 TEXT, not changed:", rel)
            bin_hits += 1
        if not k:
            continue
        if b"\0" in data[:8000]:
            print("BINARY, not changed:", rel)
            bin_hits += 1
            continue
        changed += 1
        hits += k
        top = shown("/".join(p.relative_to(a.root).parts[:2]))
        where[top] = where.get(top, 0) + 1
        if a.write:
            p.write_bytes(new)
print(f"{files} files read, {changed} with {hits} places {'changed' if a.write else 'to change'}: {where} ({len(users)} user name(s))",
      file=sys.stdout)
print(f"{arch_files} archives looked into (one level of nesting), {arch_hits} places in them need a change, {arch_unread} not read")
if arch_hits:
    print(archive_privacy.FIX_HINT)
if bin_hits:
    print(f"{bin_hits} binary or UTF-16 files hold a name and were not changed: make them again without it, or cut it by hand")
# File and folder names too (the contents pass above never looked at them; on 2026-12-10 nine evidence files still carried the old
# user name in their names). Deepest first, so a folder is renamed after what is in it.
renamed = 0
for d, sub, names in os.walk(a.root, topdown=False):
    if any(part in SKIP for part in pathlib.Path(d).relative_to(a.root).parts):
        continue
    for n in names + [s for s in sub if s not in SKIP]:
        new = n
        for r, to in rx_names:
            new = r.sub(to, new)
        if new == n:
            continue
        src, dst = pathlib.Path(d, n), pathlib.Path(d, new)
        if dst.exists():
            print("NAME TAKEN, not renamed:", shown(src.relative_to(a.root)))
            continue
        renamed += 1
        if a.write:
            src.rename(dst)
print(f"{renamed} file or folder names {'renamed' if a.write else 'to rename'}")
sys.exit(1 if arch_hits or bin_hits else 3 if arch_unread or unread else 0)
