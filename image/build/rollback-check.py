#!/usr/bin/python3
"""Stop the build if anything in the image, other than TGOS's own helper, takes a PC back to an older version, over to another image, or out of the protected parameters.

A plain rollback lasts only until the daily update, and a rebase with Bazzite's tools replaces TGOS by stock Bazzite (third review of 0.1.6, F1 and F2). So TGOS
replaces /usr/bin/bazzite-rollback-helper, which Bazzite's `brh`, `bruh` and the Bazzite Portal run. That holds for the Bazzite that TGOS is built on today. This
check makes a later Bazzite that calls rpm-ostree, bootc or ostree itself stop the build, so that a person reads the new place (fourth review, BUILD-CHECK-NARROW):

  * every text file in the folders of SCAN is searched for such a command, with line continuations joined, and so is every just file that one of them imports and every
    script that one of them starts by its whole path. Compiled programs are not read;
  * in the ujust files a match is allowed in the recipes of KNOWN, which were read; anywhere else it stops the build;
  * the file that the Bazzite Portal's desktop entry names must exist, and it is searched like the others;
  * /usr/bin/brh must be TGOS's file, and /usr/bin/bruh may only start it;
  * Bazzite's terminal tips (shown in every new terminal) must not send people to Bazzite's rollback guide: update-source.py replaces those lines.

The same files are searched for a command that takes a word of data/protected-kargs.conf from the boot entry, or sets another value for it. The base of 0.1.8 brought
`ujust check-anticheat --unset-kargs`, which deletes lockdown=integrity and three others after one question; the next start is then no Protected Gaming Mode, and
nothing says so. TGOS's way out of the protected mode is General mode, which leaves the protected entry as it is. A command that puts the word together while it runs
cannot be judged here, so it counts too, and so does an option whose name is put together (--$OP). So do a TuneD profile with another value for such a word, and a
program that names the boot entries' folder and a protected word. KNOWN_WORDS names the places that were read.

This is a guard for the build. Whether a PC is in Protected Gaming Mode is decided at run time from the measured command line and the running kernel, not here. What it
does not read: compiled programs, and a script that is started by a name that is put together or by a path relative to somewhere else (docs/known-issues.md).
"""
import argparse
import re
import sys
from fnmatch import fnmatchcase
from pathlib import Path

COMMAND = re.compile(r"\b(rpm-ostree\s+(?:rollback|rebase|deploy)|bootc\s+(?:rollback|switch)|ostree\s+admin\s+(?:deploy|set-default))\b")
TIP = re.compile(r"roll(?:ing)?[ _-]?back|rebase|\bbrh\b|\bbruh\b", re.I)
SCAN = ("usr/bin", "usr/libexec", "usr/share/ublue-os", "usr/share/yafti", "usr/share/applications", "usr/lib/systemd", "etc/systemd", "etc/xdg/autostart", "etc/profile.d",
        "usr/lib/ujust", "usr/lib/kernel/install.d", "usr/lib/tuned", "etc/tuned", "usr/lib/python3*/site-packages", "usr/lib64/python3*/site-packages")
# Also searched: a just file that a searched one imports, and a script that a searched file starts by its whole path (tester of 0.1.8, F2)
IMPORT = re.compile(r"^[ \t]*(?:import\??|mod\??[ \t]+\w+)[ \t]+(?:'([^']+)'|\"([^\"]+)\")", re.M)
CALLED = re.compile(r"(?<![\w.$/-])(/(?:usr|etc|opt)/[^\s'\"`;|&<>(){}$\\]+)")
SHELL = re.compile(r"(?:\b(?:bash|sh|zsh|dash|source|python3?|perl)|(?:^|[;&|(])[ \t]*\.)[ \t]+(?:-\S+[ \t]+)*['\"]?(/(?:usr|etc|opt)/[^\s'\"`;|&<>(){}$\\]+)", re.M)
SKIP = ("usr/share/ublue-os/docs/",)                # Bazzite's handbook: pages to read, not programs. The guide of TGOS says what differs
# (file, recipe): why this one may do it
KNOWN = {
    ("usr/share/ublue-os/just/60-custom.just", "tgos-updates"): "TGOS's own helper",
    ("usr/libexec/tgos/tgos-failed-updates", ""): "TGOS's own (D-085): `ujust tgos-updates back` moves the older of two versions that are in the boot menu already "
                                                 "to the top and notes the newer one, so that updates skip it, `put-first` moves the running one there (D-376), and a loaded copy of a skipped version is dropped "
                                                 "by ostree's rule; it loads, switches and rebases nothing",
    ("usr/libexec/tgos/tgos-repair-updates", ""): "TGOS's own (KI-609): `ujust tgos-updates repair` removes a version that does not run and whose record in ostree's store is damaged, and loads the very image that "
                                                 "runs once more, by its digest and with its signature; it says so and asks first",
    ("usr/share/ublue-os/just/40-nvidia.just", "toggle-nvk"): "stays in the PC's own namespace, where TGOS's rule requires the signature (second review, GH-4)",
    ("usr/share/ublue-os/just/92-bazzite-verify.just", "verify-image"): "acts only on unverified ghcr.io/ublue-os origins, which no TGOS has (third review)",
}
CONF = Path(__file__).resolve().parents[2] / "data" / "protected-kargs.conf"
PROTECTED = dict(word.partition("=")[::2] for line in CONF.read_text().splitlines() for word in line.split("#")[0].split())
ADDS = ("append", "append-if-missing", "args", "options")                                # rpm-ostree kargs, grubby, bootc loader-entries
# an option that changes the kernel's parameters, and its words: --delete=x, --delete "x y", or "--delete", x in a program's list (then the word is not here to read)
OPTION = re.compile(r"--(delete|delete-if-present|remove-args|replace|" + "|".join(ADDS) + r")(?![\w-])"
                    r"""(?:["']\s*[,)\]]|=?\s*(?:"([^"]*)"|'([^']*)'|([^\s"',)\]]*)))""")
WHOLE_LIST = re.compile(r"\binstutil\s+set-kargs\b|--import-proc-cmdline\b")             # these write all parameters anew
PROFILE = re.compile(r"^[ ]*cmdline\w*[ ]*=[ ]*(?!-)(.*)", re.M)                          # TuneD adds a profile's words to the boot entry ("-" takes back another profile's)
ENTRIES = re.compile(r"\bloader(?:\.\d)?/entries\b")                                    # who names this folder and a protected word may edit the boot entry by hand
BY_HAND = re.compile(r"(?<![\w.$-])(?:" + "|".join(map(re.escape, PROTECTED)) + ")=")
VARIABLE = re.compile(r"[$%{`]")
NAMED_LATER = re.compile(r"""--["'{]*[$`]""")                                         # an option whose name is put together while it runs: --$OP=lockdown=integrity
KNOWN_WORDS = {
    ("usr/share/ublue-os/just/96-bazzite-anticheat.just", "check-anticheat"): "TGOS's recipe of the same name runs in its place and never passes these options on",
    ("usr/lib/python3*/site-packages/tuned/plugins/plugin_bootloader.py", ""): "TuneD takes back only what it added itself; it keeps a list in /etc/tuned/bootcmdline",
    ("usr/lib/tuned/profiles/aws/tuned.conf", ""): "a profile for Amazon's servers that nothing here turns on; its iommu.strict=0 is for ARM processors only (uname_regex=aarch64)",
    ("usr/libexec/tgos/tgos-update-kargs", ""): "TGOS's own (D-060): it gives an update that the updater loaded the difference between the two versions' kargs.d, as bootc "
                                                "does, and takes a protected parameter away only when the new version gives it another value (kept_protected)",
}
MARK = "TGOS replaces Bazzite's rollback and rebase helper"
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
        with path.open("rb") as f:
            if b"\0" in (data := f.read(8192)):                                                   # most of the programs are binaries: their start is enough
                return None
            data += f.read()
    except OSError:
        return None
    return data.decode("utf-8", "replace")


def unprotects(body: str) -> str:
    """What in a recipe, script or TuneD profile takes a protected word away or sets another value for it, or may do so: the first such text; "" if there is none."""
    if m := WHOLE_LIST.search(body):
        return m[0]
    if (m := ENTRIES.search(body)) and BY_HAND.search(body):
        return m[0]
    if (m := NAMED_LATER.search(body)) and re.search(r"\b(kargs|grubby)\b", body):
        return m[0]
    changes = [(m[1], m[2] or m[3] or m[4] or "", m[0]) for m in OPTION.finditer(body)]
    changes += [("append", re.sub(r"^[+\\]|[\"']", "", m[1]), m[0].strip()) for m in PROFILE.finditer(body)]
    for option, words, text in changes:
        for word in words.split() or [""]:
            key, _, value = word.partition("=")
            if not key or VARIABLE.search(key):
                if option not in ADDS and re.search(r"\b(kargs|grubby)\b", body):
                    return text
            elif key in PROTECTED:
                if option in ADDS:
                    bad = value != PROTECTED[key]                                                 # the kernel takes the last one
                else:
                    bad = value in ("", PROTECTED[key]) or option == "replace" or "@" in PROTECTED[key] or VARIABLE.search(value)
                if bad:
                    return text
    return ""


def is_just(path: Path) -> bool:
    return path.name.endswith(".just") or path.name in ("justfile", "Justfile", ".justfile")


def inside(root: Path, here: Path, name: str) -> Path:
    """A path as the image sees it: a whole path from its root, another from the folder of the file that names it."""
    return root / name.lstrip("/") if name.startswith("/") else here / name


def followed(root: Path, files: set[Path]) -> tuple[set[Path], set[Path]]:
    """The files to search, with every just file that one of them imports, every file that a shell or Python is told to run, and every script that one of them names by
    its whole path (text that begins with #!, or a name that ends in .sh, .py or .just), as long as new ones come. And which of them are just files. (Before, a recipe could
    run `bash /usr/share/x/unset.sh` or import a just file from another folder, and neither was read. Tester of 0.1.8, F2.)"""
    justfiles = {p for p in files if is_just(p)}
    todo, seen = sorted(files), set(files)
    while todo:
        path = todo.pop()
        if (text := text_of(path)) is None:
            continue
        imports = {inside(root, path.parent, m[1] or m[2]) for m in IMPORT.finditer(text)} if path in justfiles else set()
        justfiles |= {i for i in imports if i.is_file()}
        run = imports | {inside(root, path.parent, m[1]) for m in SHELL.finditer(text)}
        for target in run | {inside(root, path.parent, m[1]) for m in CALLED.finditer(text)}:
            if target in seen or not target.is_file() or (script := text_of(target)) is None:
                continue
            if target in run or script.startswith("#!") or target.suffix in (".sh", ".py", ".just"):
                seen.add(target)
                todo.append(target)
                if is_just(target):
                    justfiles.add(target)
    return seen, justfiles


def check(root: Path) -> list[str]:
    found = []
    ours = {"", *recipes(text_of(root / "usr/share/ublue-os/just/60-custom.just") or "")}         # of two recipes with one name just runs TGOS's (build.sh looks)
    files = {p for d in SCAN for base in root.glob(d) for p in base.rglob("*")}
    files, justfiles = followed(root, files)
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
        parts = recipes(text) if path in justfiles else {"": joined(text)}
        for recipe, body in parts.items():
            if (m := COMMAND.search(body)) and (rel, recipe) not in KNOWN:
                found.append(f"{rel}{' (recipe ' + recipe + ')' if recipe else ''} runs `{' '.join(m.group(1).split())}`: read it, then change it or add it to KNOWN")
            if (option := unprotects(body)) and not any(fnmatchcase(rel, f) and recipe == r and r in ours for f, r in KNOWN_WORDS):
                place = f"{rel} (recipe {recipe})" if recipe else rel
                found.append(f"{place} may take a protected kernel parameter away (`{option}`): read it, then change it or add it to KNOWN_WORDS")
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


def nothing_read(root: Path) -> list[str]:
    """Without the base's files check() finds nothing, and that must not count as a base that was read (E-734)."""
    if any(f.name != "60-custom.just" for f in (root / "usr/share/ublue-os/just").glob("*.just")):
        return []
    return ["usr/share/ublue-os/just holds none of the base's recipes: where does the base keep them now?"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    a = ap.parse_args()
    found = check(a.root) + nothing_read(a.root)
    for f in found:
        print("rollback-check:", f, file=sys.stderr)
    if not found:
        print(f"rollback-check: only TGOS's helpers and {len(KNOWN) - 3} read recipes roll back, rebase or switch, "
              f"and only {len(KNOWN_WORDS)} read places can take kernel parameters away")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
