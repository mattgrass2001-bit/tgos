#!/usr/bin/python3 -I
"""Who uses io_uring, and which flaws the kernel project published in it (E-481). It reads files and runs none of them.

  io-uring.py flaws  VULNS                  the records of 2025 and 2026 whose files lie under io_uring/ (VULNS: a clone of
                                            https://git.kernel.org/pub/scm/linux/security/vulns.git)
  io-uring.py steam  LIST PACKAGE [...]     the files in packages of the Steam client that hold the word. LIST is Valve's own list, from
                                            https://client-update.steamstatic.com/steam_client_ubuntu12; each package is checked against it
The same for a base unpacked by tools/unpack-base.py: grep -rlaE "io[_-]uring" ROOT/usr. A program that calls the kernel by number alone (425 to 427) and names it nowhere is not found.
"""
import concurrent.futures, hashlib, io, json, re, sys, tarfile, urllib.request, zipfile
from pathlib import Path

WORD = re.compile(rb"\w*io[_-]uring\w*")


def flaws(vulns):
    for year in ("2025", "2026"):
        found = []
        for path in sorted(Path(vulns, "cve/published", year).glob("CVE-*.json")):
            cna = json.loads(path.read_text())["containers"]["cna"]
            files = {f for a in cna["affected"] for f in a.get("programFiles", [])}
            if any(f.startswith("io_uring/") for f in files):
                found.append(f"{path.stem}  {cna['title']}")
        print(f"{year}: {len(found)}", *found, sep="\n")


def named(data):
    return sorted({w.decode() for w in WORD.findall(data)})


def package(name, wanted):
    data = urllib.request.urlopen("https://client-update.steamstatic.com/" + wanted["file"], timeout=100).read()
    if hashlib.sha256(data).hexdigest() != wanted["sha2"]:
        raise SystemExit(f"{name}: not the file that the list names")
    files, lines = 0, []

    def look(where, content):
        nonlocal files
        if where.endswith((".tar.xz", ".tar.gz", ".tgz", ".txz")):
            with tarfile.open(fileobj=io.BytesIO(content)) as inner:
                for member in inner:
                    if member.isfile():
                        look(f"{where}!{member.name}", inner.extractfile(member).read())
            return
        files += 1
        if words := named(content):
            lines.append(f"    {where} {len(words)} {' '.join(words[:4])}")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.infolist():
            if not member.is_dir():
                look(member.filename, archive.read(member))
    return "\n".join([f"{wanted['file']}: {files} files, {len(lines)} name it", *lines])


def steam(listing, *packages):
    text = Path(listing).read_text()
    known = {m[1]: dict(re.findall(r'"(\w+)"\s+"([^"]+)"', m[2])) for m in re.finditer(r'"(\w+)"\s*\{([^{}]*)\}', text)}
    print("Steam client", re.search(r'"version"\s+"(\d+)"', text)[1])
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for lines in pool.map(lambda name: package(name, known[name]), packages):
            print(lines, flush=True)


{"flaws": flaws, "steam": steam}[sys.argv[1]](*sys.argv[2:])
