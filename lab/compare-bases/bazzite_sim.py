#!/usr/bin/env python3
"""lab/compare-bases: would image/build/update-source.py and image/build/rollback-check.py pass on a base?

  python3 -B -I bazzite_sim.py WORK NAME=ROOT [NAME=ROOT ...]

Run it INSIDE a container of the base (podman run --rm --network=none, the repo mounted read-only at /repo), with ROOT=/:
there, links such as /usr/bin/x -> /etc/alternatives/x lead into the image and not into the lab, and the base's own
python3 runs the two scripts, as in the build. For each ROOT:
 a) the recipes of rollback-check.py's KNOWN list (sha256 and text of each body), and every place in the folders it scans
    that runs rpm-ostree rollback/rebase/deploy, bootc rollback/switch or ostree admin deploy/set-default (KNOWN or not);
 b) the Bazzite Portal: its desktop entries and the file their Exec line names;
 c) update-source.py's four changes, done on copies: the updater's config.ini (without_rebase), policy.json (with_rules),
    the terminal tips (tgos_tips) and the greeting templates (tgos_motd), with what each does on this base;
 d) rollback-check.py on a copy of the folders it reads, with TGOS's image/files laid over it, c) applied and the build's own change to
    Bazzite's hardware setup made (build.sh step 6f, run from build.sh itself), in the order of image/build/build.sh: what the build would
    find. On the bare base it also runs (Bazzite's own helper is still there).
Copies go into a fresh folder under WORK, which is deleted afterward. The roots and the repo are only read. Files that
rollback-check.py never reads (above 4 MiB, or with a NUL byte in the first 8 KiB: text_of) are not copied.
"Only read" rests on build.sh for one part: step 6f is run as build.sh has it, and only its `setup=` line is turned to the copy. It holds as long as the
commands of that step read and write nothing but "$setup", as they do today. That is one more reason to run this in the container.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def module(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


us = module("update_source", REPO / "image/build/update-source.py")
rc = module("rollback_check", REPO / "image/build/rollback-check.py")
SRC = us.load_source(REPO / "data/update-source.json")
COPY = tuple(rc.SCAN) + (*(str(Path(f).parent).lstrip("/") for f in us.UPDATER_CONFIGS), "etc/containers", "etc/pki/containers")
LIMIT = 4 << 20                       # rollback-check reads no file above 4 MiB (text_of), so bigger files are not copied


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def copy_view(root: Path, dest: Path) -> None:
    def ignore(d, names):
        out = []
        for n in names:
            p = Path(d) / n
            if p.is_file() and not p.is_symlink():
                if p.stat().st_size > LIMIT:
                    out.append(n)
                else:
                    with open(p, "rb") as fh:
                        if b"\0" in fh.read(8192):
                            out.append(n)
        return out
    for d in COPY:
        if (root / d).is_dir():
            shutil.copytree(root / d, dest / d, symlinks=True, ignore=ignore, ignore_dangling_symlinks=True)
    for f in sorted((REPO / "image/files").rglob("*")):           # image/build/build.sh step 3: TGOS's files over Bazzite's
        if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
            t = dest / f.relative_to(REPO / "image/files")
            t.parent.mkdir(parents=True, exist_ok=True)
            if t.is_symlink():
                t.unlink()
            shutil.copyfile(f, t)


SETUP = "usr/libexec/bazzite-hardware-setup"


def build_step(mark: str, view: Path) -> str:
    """Run one step of image/build/build.sh on the copy: the lines between its heading `# --- MARK. ` and the next heading. Returns what went wrong, or "".

    The build changes Bazzite's hardware setup in step 6f before rollback-check.py reads it (D-243). Without that step here, the comparison said for every base, also the one
    of a released version, that the build would stop (E-1179). The lines are taken from build.sh, so that this follows the build.

    The step is run as build.sh has it, by bash with the caller's rights, and only `$setup` is turned to the copy: nothing here reads the step's text for other paths. So only
    the copy is changed as long as every command of step 6f works on "$setup" alone, as today. A later line of that step with another path would be run as written, which is why
    this tool belongs in the throwaway container of the base."""
    found = re.search(rf"^# --- {re.escape(mark)}\. [^\n]*\n(.*?)(?=^# --- )", (REPO / "image/build/build.sh").read_text(encoding="utf-8"), re.S | re.M)
    if not found or f"setup=/{SETUP}\n" not in found.group(1):
        return f"image/build/build.sh has no step {mark} that names /{SETUP} anymore: change lab/compare-bases/bazzite_sim.py with it"
    script = found.group(1).replace(f"setup=/{SETUP}\n", f"setup={shlex.quote(str(view / SETUP))}\n")
    done = subprocess.run(["bash", "-euo", "pipefail", "-c", script], capture_output=True, text=True)
    return "" if done.returncode == 0 else (done.stderr.strip() or f"exit status {done.returncode}")


def commands(root: Path) -> list[str]:
    out = []
    files = sorted({p for d in rc.SCAN for p in (root / d).rglob("*")})
    for path in files:
        rel = path.relative_to(root).as_posix()
        if rel.startswith(rc.SKIP) or (text := rc.text_of(path)) is None:
            continue
        parts = rc.recipes(text) if rel.endswith(".just") or rel.endswith("/justfile") else {"": rc.joined(text)}
        for recipe, body in parts.items():
            for m in rc.COMMAND.finditer(body):
                out.append(f"{rel}{' (recipe ' + recipe + ')' if recipe else ''}: `{' '.join(m.group(1).split())}`"
                           f"{'  [KNOWN: ' + rc.KNOWN[(rel, recipe)] + ']' if (rel, recipe) in rc.KNOWN else ''}")
    return out


def main() -> int:
    work = Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    stops = 0
    print(f"# bazzite_sim.py with {sys.executable} {sys.version.split()[0]}; repo {REPO}; update-source.json namespace {SRC['namespace']}")
    for arg in sys.argv[2:]:
        name, root = arg.split("=", 1)
        root = Path(root)
        print(f"\n=================== {name}")
        print("a) rollback-check.py KNOWN recipes in this base:")
        for (f, recipe), why in rc.KNOWN.items():
            text = rc.text_of(root / f)
            if text is None:
                print(f"   {f} ({recipe}): file absent here")
                continue
            body = rc.recipes(text).get(recipe)
            print(f"   {f}: file sha256 {sha(text)}; recipe {recipe}: " + (f"body sha256 {sha(body)}, {len(body.splitlines())} lines" if body is not None else "ABSENT"))
        print("   places that run rpm-ostree rollback/rebase/deploy, bootc rollback/switch, ostree admin deploy/set-default (folders of rollback-check.SCAN):")
        for line in commands(root):
            print(f"     {line}")
        print("b) the Bazzite Portal:")
        for entry in sorted((root / "usr/share/applications").glob("*yafti*.desktop")):
            for line in (rc.text_of(entry) or "").splitlines():
                if line.startswith("Exec="):
                    print(f"   {entry.relative_to(root)}: {line}")
        with tempfile.TemporaryDirectory(dir=work, prefix=f"{name}-") as tmp:
            view = Path(tmp)
            copy_view(root, view)
            print("c) update-source.py on copies (TGOS's files laid over the base first, as in build.sh):")
            places = [f for f in us.UPDATER_CONFIGS if (view / f.lstrip("/")).is_file()]
            print(f"   the updater's config.ini: {', '.join(places) or 'in none of the places that update-source.py knows'}")
            cfg = view / (places or us.UPDATER_CONFIGS)[0].lstrip("/")
            stops += len(places) != 1
            try:
                before = cfg.read_text()
                after = us.without_rebase(before)
                cfg.write_text(after)
                changed = [f"{a!r} -> {b!r}" for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
                print(f"   without_rebase(config.ini): ok, {len(changed)} line(s) changed: {'; '.join(changed)}")
            except SystemExit as exc:
                stops += 1
                print(f"   without_rebase(config.ini): FAILS: {exc}")
            except OSError as exc:
                print(f"   config.ini: {exc}")
            pol = view / "etc/containers/policy.json"
            try:
                policy = json.loads(pol.read_text())
                out = us.with_rules(policy, SRC)
                pol.write_text(json.dumps(out, indent=4) + "\n")
                print(f"   with_rules(policy.json): ok, rules for {len(policy['transports']['docker'])} docker scopes before, {len(out['transports']['docker'])} after; "
                      f"default {policy.get('default')}")
            except SystemExit as exc:
                stops += 1
                print(f"   with_rules(policy.json): FAILS: {exc}")
            tips = view / "usr/share/ublue-os/motd/tips"
            print(f"   tgos_tips: {us.tgos_tips(tips) if tips.is_dir() else 'no tips folder'} line(s) replaced or removed")
            motd = view / "usr/share/ublue-os/motd"
            templates = sorted(p.name for p in motd.glob("template*.md")) if motd.is_dir() else []
            print(f"   tgos_motd: {us.tgos_motd(motd, '0.1.8') if motd.is_dir() else 'no motd folder'} image line(s) of {templates} changed")
            for t in templates:
                for n, line in enumerate((motd / t).read_text().splitlines(), 1):
                    if "TGOS 0.1.8" in line or "MOTD_IMAGE" in line:
                        print(f"     {t}:{n}: {line}")
            if (view / SETUP).is_file():
                wrong = build_step("6f", view)
                stops += bool(wrong)
                print(f"   build.sh step 6f on the copy of /{SETUP}: {'FAILS: ' + wrong if wrong else 'ok'}")
            print("d) rollback-check.py:")
            raw = rc.check(root)
            print(f"   on the bare base: {len(raw)} finding(s)")
            for f in raw:
                print(f"     {f}")
            sim = rc.check(view) + rc.nothing_read(view)
            print(f"   on the copy with TGOS's files, update-source.py's changes and build.sh step 6f (what the build checks): {len(sim)} finding(s)")
            for f in sim:
                print(f"     {f}")
            stops += len(sim)
    if stops:
        print(f"\nSTOPS THE BUILD: {stops} of these results")
    return stops > 0


if __name__ == "__main__":
    raise SystemExit(main())
