#!/usr/bin/python3
"""Stops the build when the base has no longer what our lists and our two windows name: python3 check.py DESTDIR   (install.sh runs it at its end)

A name with a mistake in it fails nowhere else: KDE passes over a program that isn't there, and the file then opens in something else or not at all.
"""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
from tidy import HERE  # noqa: E402

# our first settings of a program, and the files of the program that read them. A setting with another name now would be passed over without a word
SETTINGS = {"etc/xdg/elisarc": ("usr/bin/elisa", "usr/lib64/elisa/*"), "etc/xdg/kokorc": ("usr/bin/koko",), "etc/xdg/haruna/haruna.conf": ("usr/bin/haruna",),
            "etc/skel/.config/okularpartrc": ("usr/lib64/qt6/plugins/kf6/parts/okularpart.so",)}


def unread(root: Path) -> list[str]:
    gone = []
    for name, places in SETTINGS.items():
        code = b"".join(file.read_bytes() for place in places for file in sorted(root.glob(place)) if file.is_file())
        words = re.findall(r"(?m)^\[(.+)\]$|^(\w+)=", (Path(__file__).parent / "files" / name).read_text())
        gone += [f"the setting {word} of {name}" for word in dict.fromkeys(map("".join, words)) if word.encode("utf-16le") not in code]
    return gone


def missing(root: Path) -> list[str]:
    share = root / "usr/share"
    said = (root / "etc/xdg/kde-mimeapps.list").read_text()
    lines = [x.partition("=") for x in said.splitlines() if "=" in x and not x.startswith("#")]
    windows = "".join((root / "usr/libexec/tgos" / name).read_text() for name in ("web-browser", "open-installer"))
    apps = {app for _, _, some in lines for app in some.split(";") if app} | set(re.findall(r'"([\w.-]+\.desktop)"', windows)) - {"org.telegram.desktop", "com.bitwarden.desktop"}                     # names in the Store
    kinds = {kind for kind, _, _ in lines} | {kind for file in (share / "applications").glob("zz.tgos.*.desktop") for kind in re.findall(r"(?m)^MimeType=(.*)$", file.read_text())[0].split(";") if kind}
    types = share / "mime/types"
    known = set(types.read_text().split()) | {x.split()[0] for x in (share / "mime/aliases").read_text().splitlines()}
    programs = set(re.findall(r'Subprocess\.new\(\["([^"]+)"', windows))
    pages = set(re.findall(r'"(kcm_\w+)"', windows))
    blocks = share / "ublue-os/bazaar/blocklist.yaml"
    hidden = set(re.findall(r"(?m)^\s*- ([\w.]+)$", blocks.read_text() if blocks.is_file() else ""))
    return ([f"the program {x}" for x in sorted(apps) if not (share / "applications" / x).is_file()]
            + [f"the kind of file {x}" for x in sorted(kinds) if x not in known and not x.startswith("x-scheme-handler/")]
            + [f"the command {x}" for x in sorted(programs) if not (root / "usr/bin" / x).exists() and x != "tgos-dashboard"]                     # the dashboard comes after this step
            + [f"the page {x} of Settings" for x in sorted(pages) if not list((root / "usr/lib64/qt6/plugins").glob(f"plasma/kcms/*/{x}.so")) + list((share / "applications").glob(f"{x}.desktop"))]
            + [f"the place for {x} in the Store's list of programs that are here" for x in HERE if x not in hidden])


if __name__ == "__main__":
    if gone := missing(Path(sys.argv[1])) + unread(Path(sys.argv[1])):
        sys.exit("packaging/apps: this base doesn't have\n  " + "\n  ".join(gone))
