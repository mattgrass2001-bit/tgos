#!/usr/bin/python3
"""Bazzite's TuneD profiles for "Balanced" and "Performance" also include tgos-sound-awake, which keeps the sound chip awake on mains power (D-145, docs/linux-annoyances.md item 18).

This changes one line in each of two files of the base, the `include` of usr/lib/tuned/profiles/{balanced,throughput-performance}-bazzite/tuned.conf, and nothing in /etc. The profiles keep Bazzite's names on
purpose: TuneD saves the name of the running profile in /etc/tuned/active_profile, which goes along when a PC changes to another image, and with a name that the other image does not have TuneD applies no
profile at all. A base whose two profiles are built in another way, or that gives the desktop's settings other profiles, stops the build.
"""
import argparse
import configparser
import re
from pathlib import Path

ADD = "tgos-sound-awake"
WANT = {"balanced": ("balanced-bazzite", "balanced"), "performance": ("throughput-performance-bazzite", "throughput-performance")}   # the desktop's setting: (the base's profile, what that one includes)


def change(name: str, text: str, includes: str) -> str:
    new, count = re.subn(rf"^(include[ \t]*=[ \t]*){re.escape(includes)}[ \t]*$", rf"\g<1>{includes},{ADD}", text, flags=re.M)
    if count != 1 or len(re.findall(r"^[ \t]*include[ \t]*=", text, re.M)) != 1:
        raise SystemExit(f"sound-profiles: the base's TuneD profile {name} does not have the one line \"include = {includes}\": read it again (D-145)")
    return new


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    profiles = root / "usr/lib/tuned/profiles"
    if not (profiles / ADD / "tuned.conf").is_file():
        raise SystemExit(f"sound-profiles: no TuneD profile {ADD} in the image (D-145)")
    ppd = configparser.ConfigParser(interpolation=None)
    ppd.read_string((root / "etc/tuned/ppd.conf").read_text(encoding="utf-8"))
    new = {}
    for setting, (name, includes) in WANT.items():
        if (given := ppd.get("profiles", setting, fallback=None)) != name:
            raise SystemExit(f"sound-profiles: the base gives the desktop's setting \"{setting}\" the TuneD profile {given}, not {name}: read both again (D-145)")
        conf = profiles / name / "tuned.conf"
        new[conf] = change(name, conf.read_text(encoding="utf-8"), includes)
    for conf, text in new.items():
        conf.write_text(text, encoding="utf-8")
    print("sound-profiles:", " and ".join(name for name, _ in WANT.values()), "include", ADD)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
