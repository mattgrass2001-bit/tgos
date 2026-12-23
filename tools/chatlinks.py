"""Links to chats with an AI tool, and their ids, in the repository's files or in a text (CONTRIBUTING.md, rule 4).

usage: python3 -I tools/chatlinks.py files ROOT       every file below ROOT, except .git and files over 64 MiB; archives are not opened
       python3 -I tools/chatlinks.py text  < TEXT     for example the text of a pull request or a commit message
Prints each place and "N links or ids of chats". Exit status: 0 when there is none, 1 when there is one or a file cannot be read, 2 for a wrong call.
A link to a tool's own page (https://claude.ai/code, https://claude.com/claude-code) is not a link to a chat and may stay: it names the tool.
"""
import os
import pathlib
import re
import sys

CHAT = re.compile(rb"claude\.ai/(?:code/)?(?:session|project|chat|share)[/_][0-9A-Za-z][0-9A-Za-z_-]{7,}"
                  rb"|(?<![0-9A-Za-z_])(?:session|cse|cmsg|chan)_0[0-9A-Za-z]{15,}")
STARTS = (b"claude.ai/", b"session_0", b"cse_0", b"cmsg_0", b"chan_0")   # every match begins with one: looked for first, because it is much faster
LIMIT = 64 << 20


def places(data: bytes) -> list[str]:
    if not any(s in data for s in STARTS):
        return []
    line = lambda m: data.count(b"\n", 0, m.start()) + 1
    return [f"line {line(m)}: {m[0].decode('ascii')}" for m in CHAT.finditer(data)]


def in_files(root: pathlib.Path) -> tuple[list[str], list[str]]:
    found, unread = [], []
    for folder, folders, names in os.walk(root):
        folders[:] = sorted(f for f in folders if f not in (".git", "__pycache__"))
        for name in sorted(names):
            path = pathlib.Path(folder, name)
            short = path.relative_to(root)
            found += [f"{short}, in its name: {m[0].decode('ascii')}" for m in CHAT.finditer(os.fsencode(str(short)))]
            if name == ".git" or path.is_symlink() or not path.is_file():
                continue
            try:
                if path.stat().st_size <= LIMIT:
                    found += [f"{short}, {p}" for p in places(path.read_bytes())]
            except OSError as e:
                unread.append(f"{short}: not read ({e.strerror})")
    return found, unread


def main(argv: list[str]) -> int:
    if argv[1:] == ["text"]:
        found, unread = places(sys.stdin.buffer.read()), []
    elif len(argv) == 3 and argv[1] == "files" and pathlib.Path(argv[2]).is_dir():
        found, unread = in_files(pathlib.Path(argv[2]))
    else:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    print(*unread, *found, f"{len(found)} links or ids of chats", sep="\n")
    return 1 if found or unread else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
