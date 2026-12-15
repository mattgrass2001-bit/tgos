#!/usr/bin/python3
"""Stop the build if anything in the image, other than TGOS's own helper, takes a PC back to an older version or over to another image.

A plain rollback lasts only until the daily update, and a rebase with Bazzite's tools replaces TGOS by stock Bazzite (third review of 0.1.6, F1 and F2). So TGOS
replaces /usr/bin/bazzite-rollback-helper, which Bazzite's `brh`, `bruh` and the Bazzite Portal run. That holds for the Bazzite that TGOS is built on today. This
check makes a later Bazzite that calls rpm-ostree, bootc or ostree itself stop the build, so that a person reads the new place (fourth review, BUILD-CHECK-NARROW):

  * every text file in the folders of SCAN is searched for such a command, with line continuations joined;
  * in the ujust files a match is allowed in the recipes of KNOWN, which were read; anywhere else it stops the build;
  * the file that the Bazzite Portal's desktop entry names must exist, and it is searched like the others;
  * /usr/bin/brh must be TGOS's file, and /usr/bin/bruh may only start it;
  * Bazzite's terminal tips (shown in every new terminal) must not send people to Bazzite's rollback guide: update-source.py replaces those lines.
"""
import argparse
import re
import sys
from pathlib import Path

COMMAND = re.compile(r"\b(rpm-ostree\s+(?:rollback|rebase|deploy)|bootc\s+(?:rollback|switch)|ostree\s+admin\s+(?:deploy|set-default))\b")
TIP = re.compile(r"roll(?:ing)?[ _-]?back|rebase|\bbrh\b|\bbruh\b", re.I)
SCAN = ("usr/bin", "usr/libexec", "usr/share/ublue-os", "usr/share/yafti", "usr/share/applications", "usr/lib/systemd/system", "etc/profile.d")
SKIP = ("usr/share/ublue-os/docs/",)                # Bazzite's handbook: pages to read, not programs. The guide of TGOS says what differs
# (file, recipe): why this one may do it
KNOWN = {
    ("usr/share/ublue-os/just/60-custom.just", "tgos-updates"): "TGOS's own helper",
    ("usr/share/ublue-os/just/40-nvidia.just", "toggle-nvk"): "stays in the PC's own namespace, where TGOS's rule requires the signature (second review, GH-4)",
    ("usr/share/ublue-os/just/92-bazzite-verify.just", "verify-image"): "acts only on unverified ghcr.io/ublue-os origins, which no TGOS has (third review)",
}
MARK = "TGOS does not use Bazzite's rollback and rebase helper"
RECIPE = re.compile(r"^@?([A-Za-z_][A-Za-z0-9_-]*)(?:[ \t][^\n]*?)?:(?!=)")          # name, parameters (WHAT="" too), colon; not an assignment (:=)


def joined(text: str) -> str:
    """Line continuations joined and tabs as spaces, so that a command cannot hide behind a line break."""
    return re.sub(r"\\\r?\n\s*", " ", text).replace("\t", " ")


def recipes(text: str) -> dict:
    """The bodies of a just file's recipes: {name: text}. Lines outside a recipe are under the name ''."""
    out, name = {"": []}, ""
    for line in joined(text).splitlines():
        if line[:1] not in (" ", "#", "", "[") and not re.match(r"(alias|set|import|mod|export)\b", line):
            m = RECIPE.match(line)
            name = m.group(1) if m else ""
            out.setdefault(name, []).append(line[m.end():] if m else line)       # a command after the colon is not a body, but never mind: search it too
        else:
            out.setdefault(name, []).append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def text_of(path: Path) -> str | None:
    """The text of a file, or None for a binary, a link that leads nowhere, or a very large file."""
    try:
        if not path.is_file() or path.stat().st_size > 4 << 20:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    return None if b"\0" in data[:8192] else data.decode("utf-8", "replace")


def check(root: Path) -> list[str]:
    found = []
    files = {p for d in SCAN for p in (root / d).rglob("*")}
    portal = sorted((root / "usr/share/applications").glob("*yafti*.desktop"))
    for entry in portal:                                          # the Portal's own list of actions, wherever a later Bazzite puts it
        for arg in re.findall(r"^Exec=\S*yafti\S*\s+(/\S+)", text_of(entry) or "", re.M):
            target = root / arg.lstrip("/")
            if target.is_file():
                files.add(target)
            else:
                found.append(f"{entry.relative_to(root)} names {arg}, which is not in the image: where does the Bazzite Portal read its actions now?")
    for path in sorted(files):
        rel = path.relative_to(root).as_posix()
        if rel.startswith(SKIP) or (text := text_of(path)) is None:
            continue
        parts = recipes(text) if rel.endswith(".just") or rel.endswith("/justfile") else {"": joined(text)}
        for recipe, body in parts.items():
            if (m := COMMAND.search(body)) and (rel, recipe) not in KNOWN:
                found.append(f"{rel}{' (recipe ' + recipe + ')' if recipe else ''} runs `{' '.join(m.group(1).split())}`: read it, then change it or add it to KNOWN")
    brh, helper, bruh = root / "usr/bin/brh", root / "usr/bin/bazzite-rollback-helper", root / "usr/bin/bruh"
    if MARK not in (text_of(helper) or ""):
        found.append("usr/bin/bazzite-rollback-helper is not TGOS's file")
    if brh.exists() or brh.is_symlink():
        if not (brh.is_symlink() and (brh.parent / brh.readlink()).name == helper.name):
            found.append("usr/bin/brh is not a link to bazzite-rollback-helper")
    if (text := text_of(bruh)) is not None:
        rest = [line.strip() for line in joined(text).splitlines() if line.strip() and not line.strip().startswith("#")]
        if not all(re.fullmatch(r'(if \[\[ "\$1" == "moment" \]\]; then|fi|exit|exec bazzite-rollback-helper( rollback)? "\$@")', line) for line in rest):
            found.append("usr/bin/bruh does more than start bazzite-rollback-helper: read it")
    for t in sorted((root / "usr/share/ublue-os/motd").glob("template*.md")):                       # the greeting must not name Bazzite's image as the source (E-055)
        for n, line in enumerate((text_of(t) or "").splitlines(), 1):
            if "MOTD_IMAGE_NAME" in line or "ghcr.io/ublue-os" in line:
                found.append(f"{t.relative_to(root).as_posix()}:{n} names Bazzite's image in the greeting: {line[:90]}")
    for tip in sorted((root / "usr/share/ublue-os/motd/tips").rglob("*.md")):
        for n, line in enumerate((text_of(tip) or "").splitlines(), 1):
            if TIP.search(line) and "ujust tgos-updates" not in line:
                found.append(f"{tip.relative_to(root).as_posix()}:{n} sends people to Bazzite's way back: {line[:90]}")
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    a = ap.parse_args()
    found = check(a.root)
    for f in found:
        print("rollback-check:", f, file=sys.stderr)
    if not found:
        print(f"rollback-check: only TGOS's helper and {len(KNOWN) - 1} read recipes roll back, rebase or switch")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
