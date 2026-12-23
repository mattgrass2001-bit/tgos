"""Links to chats with an AI tool, and their ids, in the repository's files or in a text (CONTRIBUTING.md, rule 4).

usage: python3 -I tools/chatlinks.py files ROOT       in a git checkout every file that git has or would add, else every file below ROOT; archives are not opened
       python3 -I tools/chatlinks.py text  < TEXT     for example the text of a pull request or the messages of commits
Prints each place and "N links or ids of chats". Exit status: 0 when there is none, 1 when there is one or a file was not read, 2 for a wrong call.
Also found: UTF-16 text, `\\_` for `_`, and %-encoded links. Not found: an id that is broken over two lines, and one inside an archive or a picture.
A link to a tool's own page (https://claude.ai/code, https://claude.com/claude-code) is not a link to a chat and may stay: it names the tool.
"""
import os
import pathlib
import re
import subprocess
import sys

CHAT = re.compile(rb"^Claude-Session:[^\r\n]*"
                  rb"|(?i:claude\.(?:ai|com))/(?:code/)?(?:session|project|chat|share)[/_][0-9A-Za-z][0-9A-Za-z_-]{7,}"
                  rb"|(?<![0-9A-Za-z])(?<![0-9A-Za-z]_)(?:session|cse|cmsg|chan)_0[0-9A-Za-z]{15,}", re.M)
STARTS = (b"claude.ai/", b"claude.com/", b"claude-session:", b"session_0", b"cse_0", b"cmsg_0", b"chan_0")   # looked for first: much faster
SPELLED = ((b"\\_", b"_"), (b"%5F", b"_"), (b"%5f", b"_"), (b"%2F", b"/"), (b"%2f", b"/"))
LIMIT = 64 << 20


def places(data: bytes) -> list[str]:
    found = []
    for text in (data, data.replace(b"\0", b"")) if b"\0" in data else (data,):      # the second: UTF-16
        for a, b in SPELLED:
            text = text.replace(a, b)
        low = text.lower()
        if not any(s in low for s in STARTS):
            continue
        line, at = 1, 0
        for m in CHAT.finditer(text):
            line, at = line + text.count(b"\n", at, m.start()), m.start()
            found.append(f"line {line}: {m[0].decode('ascii', 'replace')}")
    return list(dict.fromkeys(found))


def names(root: pathlib.Path, unread: list[str]) -> list[str]:
    # safe.directory: GitHub runs the tests as root in a container, where git refuses a checkout of another account.
    git = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True) if (root / ".git").exists() else None
    if git and git.returncode == 0:
        return sorted({os.fsdecode(n) for n in git.stdout.split(b"\0") if n})
    out = []
    for folder, folders, files in os.walk(root, onerror=lambda e: unread.append(f"{e.filename}: not read ({e.strerror})")):
        folders[:] = [f for f in folders if f not in (".git", "__pycache__")]
        out += [os.path.relpath(os.path.join(folder, f), root) for f in files + [d for d in folders if os.path.islink(os.path.join(folder, d))]]
    return sorted(out)


def in_files(root: pathlib.Path) -> tuple[list[str], list[str]]:
    found, unread = [], []
    for name in names(root, unread):
        found += [f"{name}, in its name: {p.split(': ', 1)[1]}" for p in places(os.fsencode(name))]
        path = root / name
        try:
            if path.is_symlink():                                  # git keeps where it points to
                found += [f"{name}, {p}" for p in places(os.fsencode(os.readlink(path)))]
            elif path.is_file():
                if path.stat().st_size > LIMIT:
                    unread.append(f"{name}: not read (over {LIMIT >> 20} MiB)")
                else:
                    found += [f"{name}, {p}" for p in places(path.read_bytes())]
        except OSError as e:
            unread.append(f"{name}: not read ({e.strerror})")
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
    sys.stdout.reconfigure(errors="backslashreplace")              # a file name that is not UTF-8
    sys.exit(main(sys.argv))
