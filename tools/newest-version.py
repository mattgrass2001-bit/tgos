"""Do the pages that a player reads, the notes and the list of deployments name the newest version? (RL-19)

    python3 -I tools/newest-version.py [--finished] [ROOT]

The newest version is the one with the highest number that passed the release test (release/tested-images.json) and has an installer (its checksum lies in release/). README.md, the guide and the
help page have to name it, and data/reference/deployments.json has to list both of its images. Each release needs these changes by hand (docs/build-and-test.md, "Publishing a version").

While a version is being released, they may still name the one before it, but each page has to name one version only. The release is finished when the source has a higher number (src/tgos/__init__.py):
on `dev` that comes with the last step. On `main` the number stays, so `--finished` asks there. The unit tests run this without the option.

Exit status: 0 everything names it, 1 something does not, 2 a file is missing or cannot be read.
"""
import json
import re
import sys
from pathlib import Path

LINK = r"releases/tag/v(\d+\.\d+\.\d+)\b"
# file, what it is called here, the pattern of each place where it names the version, how many of them there have to be at least
PAGES = [
    ("README.md", "a link to the page of the release", LINK, 3),
    ("docs/install-and-recovery.md", "a link to the page of the release", LINK, 2),
    ("docs/install-and-recovery.md", "the sentence that the installer is public", r"The installer ISO of (\d+\.\d+\.\d+) has been public since", 1),
    ("docs/install-and-recovery.md", "the step that downloads the installer", r"The ISO of (\d+\.\d+\.\d+) is `", 1),
    ("docs/when-something-goes-wrong.md", "the sentence that says for which version it is", r"The page is for version (\d+\.\d+\.\d+)\.", 1),
]


def number(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def problems(root: Path, finished: bool = False) -> tuple[str, list[str]]:
    """The newest version, and what still lacks it."""
    tested = sorted(json.loads((root / "release/tested-images.json").read_text()), key=number)
    installers = [v for v in tested if any((root / "release").glob(f"*-tgos.{v}-x86_64-installer.iso.sha256"))]
    if not installers:
        raise ValueError("no version in release/tested-images.json has the checksum of an installer in release/")
    newest, before = installers[-1], installers[-2:][0]
    code = re.search(r'^__version__ = "([^"]+)"', (root / "src/tgos/__init__.py").read_text(), re.M)[1]
    finished = finished or number(code) > number(newest)
    good = {newest} if finished else {newest, before}
    found = [f"release/notes-{tested[-1]}.md is missing"] * (not (root / f"release/notes-{tested[-1]}.md").is_file())
    for name, what, pattern, least in PAGES:
        said = re.findall(pattern, (root / name).read_text())
        if len(said) < least:
            found.append(f"{name}: {what}: found {len(said)} times, not {least} times. If the text was rewritten, correct the pattern in tools/newest-version.py")
        found += [f"{name}: {what} names {v}" for v in said if v not in good]
        if len(set(said)) > 1 and set(said) <= good:
            found.append(f"{name}: {what} names {' and '.join(sorted(set(said), key=number))}")
    listed = {e["image"] for e in json.loads((root / "data/reference/deployments.json").read_text())["entries"] if newest in e["releases"]}
    if finished:
        found += [f"data/reference/deployments.json has no deployment of {newest} for {image}" for image in ("tgos", "tgos-nvidia") if image not in listed]
    return newest, found


def main(argv: list[str]) -> int:
    words = [w for w in argv[1:] if w != "--finished"]
    if len(words) > 1 or any(w.startswith("-") for w in words):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        newest, found = problems(Path(words[0]) if words else Path(__file__).resolve().parents[1], "--finished" in argv)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"newest-version: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(*found, f"The newest version with an installer is {newest}: " + (f"{len(found)} places do not fit" if found else "everything names it, or may still wait for its release"), sep="\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
