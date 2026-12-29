#!/usr/bin/env python3
"""Does the look take a word of the installer away? Compares what could be read on every page and question of two walks (tour.py), one through the plain installer and one through the one with the look.

  same_words.py PLAIN_DIR LOOK_DIR     prints what is missing, and ends with 1 when it is not in the list below

Both in English, and both through the same steps. A text that packaging/look/installer/words.txt replaces counts as there when its replacement is; so does a heading that is no longer in capitals only. What is put into a text, such as a name or a size, has to be there too.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LOOK = Path(__file__).resolve().parents[2] / "packaging/look"
sys.path.insert(0, str(LOOK / "draw"))
from installer import words     # noqa: E402

# The page about the disk says this below its name, so the look doesn't say it again one line further down (look.py, TOLD)
TOLD, SAID = "nothing is written to it until you press install tgos.", "nothing is written to your disks until you press install tgos."
# What the look leaves out on purpose, and what says the same in its place: one of these has to stand on the same page
TWICE = {
    "DISTRIBUTION INSTALLATION": ["tgos"],                       # Fedora's line in the corner
    "TGOS 45 INSTALLATION": ["tgos"],                            # the same line with the name of the product
    "PRE-RELEASE / TESTING": [""],                               # is about Fedora's version, not about TGOS
    "Encryption": ["encrypt my data"],                           # the check box below it
    "Device Selection": ["pick the disk for tgos"],              # the first line; the page's name is Disk
    "Note:  The settings you make on this screen will not be applied until you click on the main menu's 'Begin Installation' button.": [SAID],
    "Copying TGOS to the disk": ["tgos is installed"],           # the last step, which goes when the installation is done
    "INSTALLATION PROGRESS": ["tgos is installed"],
    "us": ["english (us)", "installing tgos", "tgos is installed"],         # the keyboard's layout, by its whole name; nobody needs it while it installs
}
# What a text brings along and ours leaves out: Fedora's number, and the part of the world before a city
DROPPED = re.compile(r"^45$|^\w+/")
# A page has the name that it has on the main page
NAMES = {"ROOT ACCOUNT": "System account", "TIME & DATE": "Time and date", "INSTALLATION DESTINATION": "Disk", "NETWORK & HOST NAME": "Network"}


def same(text: str) -> str:
    """Without what the look may change: capitals, spaces and ends of lines, the version of Fedora."""
    return " ".join(re.sub(r"\bTGOS[ -]45\b", "TGOS", text).lower().split())


def main(argv: list[str]) -> int:
    plain, look = (json.loads((Path(d) / "texts.json").read_text()) for d in argv)
    if not plain or set(plain) != set(look):
        print(f"the two walks have other steps: {', '.join(sorted(set(plain) ^ set(look))) or 'none at all'}")
        return 1
    ours = {}
    for old, new in words((LOOK / "installer/words.txt").read_text()).items():
        for text in re.split(r"%\(?\w*\)?[sd]|\{\w*\}", re.sub("<[^>]*>", "", new)):         # with something put in, each part of it counts
            ours.setdefault(shape(old), []).append(same(text.replace("_", "")))
    lost = 0
    for step, texts in plain.items():
        there = " ".join(same(t) for t in look.get(step, []))
        for text in dict.fromkeys(texts):
            if re.fullmatch(r"\d\d", text):      # the clock
                continue
            if same(NAMES.get(text, text)) in there or any(instead in there for instead in TWICE.get(text, [])):
                continue
            new, put_in = next(((parts, found.groups()) for old, parts in ours.items() if (found := re.fullmatch(old, text.strip(), re.S))), (None, ()))
            new = new and new + [same(DROPPED.sub("", p)) for p in put_in]
            if new and SAID in there:
                new = [part.removesuffix(TOLD) for part in new]
            if new is None or not all(part in there for part in new):
                lost += 1
                print(f"{step}: {text!r}" + (f", and not our words for it either: {new}" if new else ""))
    print(f"{sum(map(len, plain.values()))} texts on {len(plain)} pages and questions, {lost} missing")
    return bool(lost)


def shape(old: str) -> str:
    """Anaconda's words as a pattern: what it puts in can be anything."""
    old = old.rpartition("\x04")[2].replace("_", "")
    old = re.sub(r"<[^>]*>", "", old)
    return "(.*)".join(re.escape(part) for part in re.split(r"%\(?\w*\)?[sd]|\{\w*\}", old))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
