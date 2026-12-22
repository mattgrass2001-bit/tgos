#!/usr/bin/python3
"""The desktop's power settings "Balanced" and "Performance" get TGOS's TuneD profiles on mains power (D-145, docs/linux-annoyances.md item 18).

tuned-ppd answers the desktop's power settings and looks up the TuneD profile of each in /etc/tuned/ppd.conf: section [profiles] on mains power, [battery] on
battery. This changes two lines of the base's [profiles] and nothing else. The profiles include the base's own ones and add one script.
A base that maps the two settings to other profiles stops the build: TGOS's profiles would then hide what the base changed.
"""
import argparse
import re
from pathlib import Path

WANT = {"balanced": ("balanced-bazzite", "tgos-balanced"), "performance": ("throughput-performance-bazzite", "tgos-performance")}   # setting: (the base's, TGOS's)


def change(text: str) -> str:
    out, section, done = [], "", []
    for line in text.splitlines(keepends=True):
        if m := re.fullmatch(r"\[([^\]]+)\]\s*", line):
            section = m[1]
        m = re.fullmatch(r"([a-z-]+)(\s*=\s*)(\S+)(\s*)", line)
        if section == "profiles" and m and m[1] in WANT:
            base, ours = WANT[m[1]]
            if m[3] != base:
                raise SystemExit(f"power-profiles: the base gives \"{m[1]}\" the TuneD profile {m[3]!r}, not {base!r}: read it and image/files/usr/lib/tuned/profiles again (D-145)")
            line = m[1] + m[2] + ours + m[4]
            done.append(m[1])
        out.append(line)
    if sorted(done) != sorted(WANT):
        raise SystemExit(f"power-profiles: [profiles] of the base's ppd.conf sets {done}, not each of {sorted(WANT)} once (D-145)")
    return "".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    for name in [p for pair in WANT.values() for p in pair]:
        if not (root / "usr/lib/tuned/profiles" / name / "tuned.conf").is_file():
            raise SystemExit(f"power-profiles: no TuneD profile {name} in the image (D-145)")
    conf = root / "etc/tuned/ppd.conf"
    conf.write_text(change(conf.read_text(encoding="utf-8")), encoding="utf-8")
    print("power-profiles: on mains power", ", ".join(f"{k} = {ours}" for k, (_, ours) in WANT.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
