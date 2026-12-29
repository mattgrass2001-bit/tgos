#!/usr/bin/python3
"""Takes the QML files that a patch changes out of the program that holds them: python3 originals.py PATCH OUT FILE...   (build.sh runs it)

A program of KDE's has its QML files inside, compiled and also as they were written: after four bytes with the length, the bigger ones packed with zstd. So the original is the
one of the program that goes into the image, with all that Fedora may have changed in it, and no archive has to be fetched. What tells one file from another here are the lines
that the patch wants to see. A new version of a program needs nothing as long as it still has these lines. When it has them no more, the build stops here: look at the new file,
and write the patch again. It stops too when the program asks for no file of that name anymore, because then nobody would ever see ours."""
import re
import subprocess
import sys
from pathlib import Path

LONGEST = 1 << 20


def texts(program: bytes) -> set[bytes]:
    found, end = set(), 0
    for packed in re.finditer(rb"\x28\xb5\x2f\xfd", program):
        at = packed.start()
        length = int.from_bytes(program[max(at - 4, 0):at], "big")
        if 8 < length < LONGEST:
            opened = subprocess.run(["zstd", "-dcq"], input=program[at:at + length], capture_output=True)
            if opened.returncode == 0:
                found.add(opened.stdout)
    for line in re.finditer(rb"\nimport ", program):
        at = line.start()
        if at < end:                                        # one of the lines of the file before
            continue
        zero = program.rfind(b"\0", 0, at)                  # the length has at least one of them in front of its last two bytes
        for start in (zero + 3, zero + 2):
            length = int.from_bytes(program[max(start - 4, 0):start], "big")
            if at < start + length <= len(program) and length < LONGEST and b"\0" not in program[start:start + length]:
                found.add(program[start:start + length])
                end = start + length
                break
    return found


def wanted(patch: str) -> dict[str, list[bytes]]:
    """For each file that the patch changes the pieces that it has to have, in their order."""
    files: dict[str, list[bytes]] = {}
    for part in re.split(r"(?m)^--- a/", patch)[1:]:
        name, _, rest = part.partition("\n")
        pieces = []
        for hunk in re.split(r"(?m)^@@ .*\n", rest)[1:]:
            pieces.append("".join(x[1:] for x in hunk.splitlines(keepends=True) if x[0] in " -").encode())
        files[name.split("\t")[0]] = pieces
    return files


def fits(text: bytes, pieces: list[bytes]) -> bool:
    at = 0
    for piece in pieces:
        at = text.find(piece, at)
        if at < 0:
            return False
        at += len(piece)
    return True


def main(patch: str, out: str, *files: str) -> None:
    programs = [Path(x).read_bytes() for x in files if Path(x).is_file()]
    have = set().union(*map(texts, programs))
    for name, pieces in wanted(Path(patch).read_text()).items():
        if not any(f"/qt/qml/{name}".encode("utf-16-le") in x for x in programs):
            sys.exit(f"qml/programs/{Path(patch).name}: the program asks for no {name} anymore. Find out where its lines are now")
        found = [x for x in have if fits(x, pieces)]
        if len(found) != 1:
            sys.exit(f"qml/programs/{Path(patch).name}: {len(found) or 'none'} of the {len(have)} QML files inside of the program can be {name}. The program has another version of it: "
                     "compare it with ours, and write this patch again")
        to = Path(out) / name
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(found[0])


if __name__ == "__main__":
    main(*sys.argv[1:])
