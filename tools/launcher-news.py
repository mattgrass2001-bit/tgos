#!/usr/bin/python3
"""Do today's versions of Steam, the Epic Games Launcher and Heroic still write their logs in the form that TGOS reads? (E-813, E-802, D-407)

    python3 -I tools/launcher-news.py [--steam FILE.zip] [--epic FILE.AppImage] [--heroic app.asar]

`tgos why` reads what these launchers write down about a game's start and end (src/tgos/gamelogs.py). None promises to keep that form, and all are updated often. So this fetches what each of
them gives a new player today, about 80, 180 and 10 MB, and looks for the texts in the program itself:

* Steam: the sentences that its library writes into the log stand in it with gaps for the numbers. The gaps are filled, and TGOS's own reader has to understand the result. The same holds for the name of
  the unit that Steam makes for each game, by which TGOS knows about a game when the log says nothing.
* Epic's launcher: the words that mark a start, an end and the check for Easy Anti-Cheat, and the names of the fields behind them. How a whole line is put together cannot be read out of the program.
* Heroic, as Flathub has it: the words of its lines about a start, an end and its Stop button, and the names of the folders that hold its logs. Of its tools for the stores, and of Wine, nothing is looked at.

Nothing is installed or started, and nothing is kept. With --steam, --epic or --heroic a file is taken that is there already. `unsquashfs` unpacks the AppImage (squashfs-tools). A workflow on GitHub runs this
once a week and keeps one issue open as long as something is missing (.github/workflows/launcher-news.yml). `tgos why` itself notices a changed log on a PC too, and says so.

Exit status: 0 everything is there, 1 something is missing or reads differently, 2 it could not be found out.
"""
import argparse
import hashlib
import http.client
import re
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tgos import gamelogs, whygame  # noqa: E402

STEAM = "https://client-update.steamstatic.com/"
EPIC = "https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage"
FLATHUB = "https://dl.flathub.org/repo/"
HEROIC = "refs/heads/app/com.heroicgameslauncher.hgl/x86_64/stable"
MOST = 600 << 20                     # bytes that one file may have
TIME = "[2026-12-24 10:00:00] "
# The sentences of Steam's log that TGOS needs: (a part that finds the sentence in the library, what goes into its gaps, the reader's pattern, what the pattern has to find).
LINES = (
    ("adding PID %d as a tracked process \"", ("570", "4711", "/games/proton waitforexitandrun /games/x.exe"), gamelogs.STEAM_ADD, ("570", "4711", '"/games/proton waitforexitandrun /games/x.exe"')),
    ("no longer tracking PID %d, exit code", ("570", "4711", "-1"), gamelogs.STEAM_GONE, ("570", "4711", "-1")),
    ("was launched outside Steam", ("570", "4711", "4712"), gamelogs.STEAM_OUTSIDE, ("570", "4711")),
    ("from running list\n", ("570",), gamelogs.STEAM_END, ("570",)),
)
WORDS = {"the start of a game": ("Spawning game process", "Launch.GameSpawning"), "the end of a game": ("Game session ended", "Launch.SessionEnded"),
         "its check for Easy Anti-Cheat": ("EAC readiness checked: ", " failing (", "Compat.EacReadinessChecked"), "the fields of a line": ("app_id", "exit_code"),
         "the names of what Easy Anti-Cheat needs": tuple(whygame.EPIC_NAMES), "where its data lies": ("com.epicgames.eglv2", "compat/compatdata")}

HEROICS = {"the start of a game": ("Launching", "Native?", "Installed in:", "Managed by a third-party app:", gamelogs.HEROIC_SETTINGS.strip(), "Game Output:", "Logging to file(s) "),
           "the end of a game": (gamelogs.HEROIC_END, gamelogs.HEROIC_AFTER, "Running script before "), "a start that failed": ("Launch aborted:", "An exception occurred when launching the game:", "Wine version "),
           "its Stop button": ("Aborting not possible. Could not find a matching abort controller for", "Trying to kill", "Abort command"), "logs that are switched off": ("IMPORTANT: Logs are disabled",),
           "the Windows folder of a game": ("winePrefix",)}
HEROICS_PLACES = {"the folder of its logs": rb"""["'`]Heroic["'`],\s*["'`]logs["'`]""", "the folder of a game's log": rb"""["'`]games["'`],\s*`\$\{[\w.$]{1,40}\}_\$\{[\w.$]{1,40}\}`"""}


def fetch(url: str, to: Path) -> str:
    """The file's whole address in the end: a version stands in it."""
    with urllib.request.urlopen(url, timeout=60) as answer, to.open("wb") as f:
        size = 0
        while part := answer.read(1 << 20):
            size += len(part)
            if size > MOST:
                raise ValueError("the file is far bigger than it was")
            f.write(part)
        return answer.geturl()


def sentences(data: bytes, part: str) -> list[str]:
    """The texts in a program that hold PART: each ends with a zero byte."""
    out = []
    for m in re.finditer(re.escape(part.encode()), data):
        begin, end = data.rfind(b"\0", max(0, m.start() - 300), m.start()) + 1, data.find(b"\0", m.end(), m.end() + 300)
        if begin and end > 0:
            out.append(data[begin:end].decode("utf-8", "replace"))
    return list(dict.fromkeys(out))


def filled(text: str, values: tuple[str, ...]) -> str:
    """A sentence with VALUES in its gaps, as printf would put them in."""
    rest = iter(values)
    return re.sub(r"%(?:l{0,2}|z)[dus]", lambda _: next(rest, "?"), text).rstrip("\n")


def steam(package: Path) -> list[str]:
    """What is missing or reads differently in Steam's package of programs."""
    out = []
    with zipfile.ZipFile(package) as z:
        library, wrapper = (z.read(next(n for n in z.namelist() if n.endswith(x))) for x in ("/steamclient.so", "/steam-launch-wrapper"))
    for part, values, pattern, want in LINES:
        found = [filled(x, values) for x in sentences(library, part)]
        if not any((m := pattern.match(TIME + x)) and tuple(g for g in m.groups()[1:] if g is not None) == want for x in found):
            out.append(f"Steam: no sentence with \"{part.strip()}\" that TGOS can read" + (f". There is: {ascii(found[0])[:200]}" if found else ""))
    further = [filled(x, ("570", "4712")) for x in sentences(library, "adding PID %d as a tracked process") if '"' not in x]
    if not any((m := gamelogs.STEAM_ADD.match(TIME + x)) and not gamelogs.command_in(m) for x in further) or any((m := gamelogs.STEAM_ADD.match(TIME + x)) and gamelogs.command_in(m) for x in further):
        out.append("Steam: no sentence about a game's further processes that TGOS can tell from a start" + (f". There is: {ascii(further[0])[:200]}" if further else ""))
    if not any(gamelogs.STEAM_UNIT.fullmatch(filled(x, ("570", "4711"))) for x in sentences(wrapper, ".scope")):
        out.append("Steam: the unit of a game has another name than app-steam-app<number>-<number>.scope")
    if b"\0gameprocess_log\0" not in library:
        out.append("Steam: the log gameprocess_log is gone or has another name")
    return out


def steams_package(to: Path) -> str:
    """Steam's version. Its list of packages names each file and its hash."""
    fetch(STEAM + "steam_client_ubuntu12", to)
    text = to.read_text(encoding="utf-8", errors="replace")
    version, own = re.search(r'"version"\s+"(\d{1,20})"', text), re.search(r'"bins_ubuntu12"\s*\{([^}]*)\}', text)
    file, sha = (re.search(rf'"{key}"\s+"([A-Za-z0-9._-]{{1,200}})"', own[1])[1] for key in ("file", "sha2"))
    fetch(STEAM + file, to)
    with to.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != sha:
            raise ValueError("Steam's package is not the one that its list names")
    return version[1]


def program(image: Path, folder: Path) -> Path:
    """Epic's launcher out of its AppImage: behind a small ELF program lies a squashfs."""
    with image.open("rb") as f:
        head = f.read(4 << 20)
    at = next((i for i in (m.start() for m in re.finditer(b"hsqs", head)) if len(head) >= i + 96 and struct.unpack_from("<HH", head, i + 28) == (4, 0)), None)
    if at is None:
        raise ValueError("no squashfs in Epic's AppImage")
    subprocess.run(["unsquashfs", "-q", "-n", "-no-xattrs", "-o", str(at), "-d", str(folder / "root"), str(image), "usr/bin/*"], check=True, stdout=subprocess.DEVNULL, timeout=300)
    return max((p for p in (folder / "root/usr/bin").iterdir() if p.is_file() and not p.is_symlink()), key=lambda p: p.stat().st_size)


def epic(file: Path) -> list[str]:
    data = file.read_bytes()
    missing = {what: [x for x in marks if x.encode() not in data] for what, marks in WORDS.items()}
    return [f"Epic's launcher: {what}: missing in the program: {', '.join(repr(x) for x in gone)}" for what, gone in missing.items() if gone]


def heroics_program(to: Path) -> str:
    """Heroic's version at Flathub. Flathub keeps an app as single files, each under the checksum of its content (OSTree): from the app's version by one list for
    each folder to the file that holds Heroic's own program."""
    def thing(checksum: str, kind: str) -> bytes:
        fetch(f"{FLATHUB}objects/{checksum[:2]}/{checksum[2:]}.{kind}", to)
        data = to.read_bytes()
        if kind != "filez" and hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError("Flathub's list is not the one that was asked for")
        return data

    fetch(FLATHUB + HEROIC, to)
    if not re.fullmatch(r"[0-9a-f]{64}", version := to.read_text(encoding="ascii").strip()):
        raise ValueError("Flathub names no version of Heroic")
    data = thing(version, "commit")
    at = len(data) - 64 - 6 * (1 if len(data) < 1 << 8 else 2 if len(data) < 1 << 16 else 4)          # the last of the fields: the checksum of the top folder, that of its rights, and where the six before it end
    for name in ("files", "bin", "heroic", "resources", "app.asar"):
        data = thing(data[at:at + 32].hex(), "dirtree")
        at = data.index(name.encode() + b"\0") + len(name) + 1         # behind a name stands its checksum
    data = thing(data[at:at + 32].hex(), "filez")
    unpack = zlib.decompressobj(-15)
    to.write_bytes(unpack.decompress(data[8 + int.from_bytes(data[:4], "big"):], MOST))                # in front: the file's rights, and how long that part is
    if not unpack.eof:
        raise ValueError("Heroic's program is cut off or far bigger than it was")
    said = re.search(rb'"version":"(\d[0-9A-Za-z.+-]{0,40})","versionNames"', to.read_bytes())
    return said[1].decode() if said else version[:12]                    # else the first letters of the version's number at Flathub


def heroic(file: Path) -> list[str]:
    data = file.read_bytes()
    missing = {what: [x for x in marks if x.encode() not in data] for what, marks in HEROICS.items()}
    out = [f"Heroic: {what}: missing in the program: {', '.join(repr(x) for x in gone)}" for what, gone in missing.items() if gone]
    return out + [f"Heroic: {what} has another name" for what, pattern in HEROICS_PLACES.items() if not re.search(pattern, data)]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    p.add_argument("--steam", type=Path, help="Steam's package bins_ubuntu12.zip, instead of today's")
    p.add_argument("--epic", type=Path, help="Epic's AppImage, instead of today's")
    p.add_argument("--heroic", type=Path, help="Heroic's app.asar, instead of today's")
    args = p.parse_args(argv)
    news, failed = [], False
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        for name in ("Steam", "the Epic Games Launcher", "Heroic"):
            try:
                if name == "Steam":
                    package = args.steam or folder / "steam"
                    version = "from a file" if args.steam else steams_package(package)
                    found = steam(package)
                elif name == "Heroic":
                    file = args.heroic or folder / "heroic"
                    version = "from a file" if args.heroic else heroics_program(file)
                    found = heroic(file)
                else:
                    image = args.epic or folder / "epic"
                    where = "" if args.epic else fetch(EPIC, image)
                    version = "from a file" if args.epic else m[1].replace("%2B", "+") if (m := re.search(r"/EGLv2/([0-9A-Za-z._%+-]{1,60})/", where)) else "unknown"
                    found = epic(program(image, folder))
            except (OSError, ValueError, KeyError, TypeError, StopIteration, http.client.HTTPException, zipfile.BadZipFile, zlib.error, subprocess.SubprocessError) as exc:
                print(f"{name}: could not be looked at: {type(exc).__name__}: {ascii(str(exc))[:300]}", file=sys.stderr)
                failed = True
                continue
            print(f"{name}, version {version}: " + ("TGOS reads its log." if not found else "its log has changed:"))
            for x in found:
                print(f"- {x}")
            news += found
    return 1 if news else 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
