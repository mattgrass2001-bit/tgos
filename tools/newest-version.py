"""Do the pages that a player reads, the lists and the notes name the newest version?

    python3 -I tools/newest-version.py [--finished] [ROOT]

The newest version is the one with the highest number that passed the release test (release/tested-images.json) and that a person can download. README.md, the guide and the help page have to name it, its
notes and its installer's checksum have to lie in release/, and data/reference/deployments.json has to list both of its images (docs/build-and-test.md, "Publishing a version").

While it is being released, all pages may still name the version before. As soon as one names the new one, all have to. The unit tests ask this way; `--finished`, for the last step of a release, wants the newest.

Exit status: 0 everything fits, 1 something does not, 2 a file is missing or cannot be read.
"""
import json
import re
import sys
from pathlib import Path

# Two facts come from what is written for people anyway. Which version is out: the pages say it. The number in the source does not, because it is raised on `dev`, and on the branch of an urgent version,
# while the pages still wait. What became of a version: its notes, which are the text of its page on GitHub. With a paragraph that begins with one of these words nobody is to download it. The field "withdrawn"
# in the list of deployments says something else: the check K-11 refuses every PC that runs the version.
WITHDRAWN, NO_INSTALLER = "**Withdrawn.**", "**No installer.**"

VERSION = r"(\d+\.\d+\.\d+)\b"
LINK = r"/tgos/releases/tag/v" + VERSION
# The places that each page keeps, whatever else is rewritten. Any other place of these kinds only has to name the right one.
ANYWHERE = {"a link to a release": LINK, "the words of a link to a release": r"\[release `v" + VERSION + r"`\]\(", "a file of an installer": r"-tgos\." + VERSION + "-x86_64-installer"}
PAGES = {
    "README.md": {
        'the link "Download" at the top': r"\[\*\*Download\*\*\]\([^)]*" + LINK,
        'the link in the step "Download TGOS"': r"\*\*Download TGOS\*\* from the \[release page\]\([^)]*" + LINK,
    },
    "docs/install-and-recovery.md": {
        "the sentence that the installer is public": rf"The installer ISO of {VERSION} has been public since",
        "the step that downloads the installer": rf"The ISO of {VERSION} is `",
    },
    "docs/when-something-goes-wrong.md": {"the sentence that says for which version it is": rf"The page is for version {VERSION}\."},
}


def number(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def problems(root: Path, finished: bool = False) -> tuple[str, str, list[str]]:
    """The newest version, the one that the pages have to name now, and what does not fit."""
    tested = sorted(json.loads((root / "release/tested-images.json").read_text()), key=number)
    notes = {v: "\n" + p.read_text() for v in tested if (p := root / f"release/notes-{v}.md").is_file()}
    out = [v for v in tested if f"\n{WITHDRAWN}" not in notes.get(v, "")]
    installers = [v for v in out if f"\n{NO_INSTALLER}" not in notes.get(v, "")]
    if not installers:
        raise ValueError("release/tested-images.json has no version that a person can download")
    newest, before = installers[-1], installers[-2:][0]

    said = []                                          # file, place, the version that it names
    for name, places in PAGES.items():
        text = " ".join((root / name).read_text().split())                        # a sentence may be wrapped in another place
        for what, pattern in places.items():
            said += [(name, what, v) for v in re.findall(pattern, text)] or [(name, what, None)]
            text = re.sub(pattern, "", text)
        said += dict.fromkeys((name, what, v) for what, pattern in ANYWHERE.items() for v in re.findall(pattern, text))
    named = {v for *_, v in said}
    want = before if not finished and before in named and newest not in named else newest

    found = [] if tested[-1] in notes else [f"release/notes-{tested[-1]}.md is missing"]
    for v in installers:
        if (n := len(list((root / "release").glob(f"*-tgos.{v}-x86_64-installer.iso.sha256")))) != 1:
            found.append(f'release/ has {n} checksums of the installer of {v}, not one. If it has no installer, its notes need a paragraph that begins with "{NO_INSTALLER}"')
    found += [f"{name}: {what} names {v}, not {want}" if v else f"{name}: {what} is not there. If the text was rewritten, correct the pattern in tools/newest-version.py" for name, what, v in said if v != want]
    listed = {(e["image"], v) for e in json.loads((root / "data/reference/deployments.json").read_text())["entries"] for v in e["releases"]}
    for v in sorted({want, out[-1]} if finished else {want}, key=number):          # out[-1]: PCs also run a version that has no installer
        found += [f"data/reference/deployments.json has no deployment of {v} for {image}" for image in ("tgos", "tgos-nvidia") if (image, v) not in listed]
    return newest, want, found


def main(argv: list[str]) -> int:
    words = [w for w in argv[1:] if w != "--finished"]
    if len(words) > 1 or any(w.startswith("-") for w in words):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        newest, want, found = problems(Path(words[0]) if words else Path(__file__).resolve().parents[1], "--finished" in argv)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"newest-version: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    end = f"places that do not fit: {len(found)}" if found else "everything names it" if want == newest else f"its release is not finished, and everything still names {want}"
    print(*found, f"The newest version with an installer is {newest}: {end}", sep="\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
