#!/usr/bin/env python3
"""The commands of docs/update-keys.md for the way back from the version with the new keys (D-362, E-704), as they stand there, in a copy of the repository, with keys made here.

  take_back.py ROOT DIR        ROOT: Bazzite's base, unpacked by tools/unpack-base.py. DIR: a folder that does not exist yet; DIR/take-back stays, for its unit tests

BAD is this checkout with test keys, called 0.9.0; NEW is 0.9.1. Then the rule for updates of both editions is built as image/build/build.sh does it, and tools/update-keys.py judges it as
`sign` does before a signature. No image is built, and no key of TGOS is read.
"""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec

REPO, ROOT, DIR = Path(__file__).resolve().parents[3], Path(sys.argv[1]), Path(sys.argv[2])
BAD, NEW = "0.9.0", "0.9.1"
spec = importlib.util.spec_from_file_location("update_keys", REPO / "tools/update-keys.py")
uk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uk)
bad = 0


def sh(*args, cwd=REPO, **kw):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, **kw)
    if p.returncode:
        raise SystemExit(f"{args}: exit {p.returncode}\n{p.stdout}{p.stderr}")
    return p.stdout


def check(good, what):
    global bad
    bad += not good
    print("ok " if good else "BAD", what)


# --- BAD: this checkout as it is committed, with new public keys in it and in the lists ---
here = DIR / "tgos"
sh("git", "clone", "-q", str(REPO), str(here))
for ref in ("9a60eceb", "v0.1.10"):
    sh("git", "cat-file", "-e", ref + "^{commit}", cwd=here)
secret = {n: ec.generate_private_key(ec.SECP256R1()) for n in ("main", "spare", "developer")}
public = {n: uk.public_text(k) for n, k in secret.items()}
(here / "release/update-keys.json").write_text(json.dumps({"public": public, "proofs": {n: uk.sign(k, (uk.PROOF % public[n]).encode()) for n, k in secret.items()}}))
print(sh("python3", "-I", "tools/new-update-keys.py", cwd=here), end="")
sh("python3", "-I", "tools/tested-images.py", "add", BAD, "tgos=sha256:" + "b" * 64, "tgos-nvidia=sha256:" + "c" * 64, cwd=here)


def listed(tree, version):
    """Boot files of its own for each image of VERSION, as every version has them: the kernel of 0.1.10 and another initramfs. The digests are made up."""
    file = tree / "data/reference/boot-files.json"
    doc = json.loads(file.read_text())
    for old in [e for e in doc["entries"] if e["releases"] == ["0.1.10"]]:
        own = hashlib.sha256(f"{version} {old['image']}".encode()).hexdigest()
        doc["entries"].append(old | {"releases": [version], "initrd": [{"sha256": own, "size": 269432875}], "published_images": [f"ghcr.io/mattgrass2001-bit/{old['image']}@sha256:{own}"]})
    file.write_text(json.dumps(doc, indent=1) + "\n")


listed(here, BAD)
git = ("git", "-c", "user.name=test", "-c", "user.email=test")
sh(*git, "add", "-A", cwd=here)
sh(*git, "commit", "-qm", "BAD, for a test", cwd=here)
sh("git", "tag", "v" + BAD, cwd=here)

# --- the commands of the guide ---
block = re.search(r"```\n(git worktree add -b release/NEW .*?)```", (here / "docs/update-keys.md").read_text(), re.S)[1]
block = re.sub(r"\bBAD\b", "v" + BAD, re.sub(r"\bNEW\b", NEW, block))
print("\n" + block + sh("bash", "-euc", block, cwd=here), end="")
new = DIR / "take-back"

print("\nWhat goes into an image and is not as in v0.1.10:")
changed = [line for line in sh("git", "status", "--short", "-uall", "--", "image", "src", "data", "packaging", "lab/bases.sh", "lab/image-build.sh", "lab/lib.sh", cwd=new).splitlines()]
print("\n".join("  " + line for line in changed))
want = {"data/update-source.json", "image/Containerfile", "image/build/update-source.py", "src/tgos/__init__.py", "image/files/usr/lib/systemd/system/tgos-update-rule.service",
        "image/files/usr/libexec/tgos/tgos-update-rule", *(f"image/files/{uk.PKI}{n}" for n in ("tgos-updates.pub", "tgos-updates-backup.pub", "tgos-dev.pub")),
        *(f"data/reference/{n}.json" for n in ("boot-files", "deployments", "kernel-modules", "grub-allowlist", "shim-allowlist"))}
check({line[3:] for line in changed} <= want and len(changed) >= 10, "only the number, the keys, D-360's part and BAD's lists are new")
check(not re.search(r"0\.1\.10", (new / "src/tgos/__init__.py").read_text()) and f"ARG TGOS_VERSION={NEW}" in (new / "image/Containerfile").read_text(), f"the number is {NEW}")

started = " ".join(f.read_text() for f in [*(new / ".github/workflows").glob("*.yml"), *(f for f in (new / ".github/scripts").glob("*.sh") if f.name not in ("window.sh", "console.sh"))])
check("window.sh" not in started and "console.sh" not in started, "nothing in it starts the two scripts for windows that 0.1.10 does not have")
named = {f for s in [new / ".github/workflows/image.yml", *(f for f in (new / ".github/scripts").glob("*.sh") if f.name not in ("window.sh", "console.sh"))] for f in re.findall(r"\b(?:lab|tools|image|release)/[\w./-]+\.(?:sh|py|json)\b", s.read_text())}
check(len(named) > 5 and all((new / f).is_file() for f in named - {"release/signatures/VERSION.json"}), "GitHub's scripts, which come from BAD, find every file of the project that they name: " + ", ".join(sorted(named)))

for edition in ("desktop", "nvidia-open"):
    image = DIR / edition
    (image / "usr/share/tgos").mkdir(parents=True)
    for part in ("etc/containers", "etc/pki/containers", "usr/share/bazzite-updater", "usr/share/ublue-os/motd"):
        shutil.copytree(ROOT / part, image / part, symlinks=True)
    shutil.copytree(new / "image/files/etc/pki/containers", image / "etc/pki/containers", dirs_exist_ok=True)
    (image / "usr/share/tgos/image-info.json").write_text(json.dumps({"tgos_version": NEW, "build_id": "release"}))
    print("\n" + sh("python3", "image/build/update-source.py", "--source", "data/update-source.json", "--variant", edition, "--root", str(image), cwd=new), end="")
    files = {str(f.relative_to(image)): f.read_bytes() for f in image.rglob("*") if f.is_file() and uk.OF_THE_RULE.fullmatch(str(f.relative_to(image)))}
    try:
        uk.check_rule(files, public)
        said = "yes"
    except uk.Stop as e:
        said = str(e)
    check(said == "yes", f"{edition}: `sign` finds the rule and the keys that belong to the new keys: {said}")
    try:
        uk.check_rule(files, {"main": uk.FIRST["first-main"], "spare": uk.FIRST["first-spare"]})
        said = "yes"
    except uk.Stop as e:
        said = str(e)
    check(said != "yes", f"{edition}: ... and not those of 0.1.10")

sh("python3", "-I", "tools/tested-images.py", "add", NEW, "tgos=sha256:" + "d" * 64, "tgos-nvidia=sha256:" + "e" * 64, cwd=new)
tested = json.loads((new / "release/tested-images.json").read_text())
sh("git", "checkout", "-q", "v" + BAD, "--", "release/tested-images.json", cwd=new)
stick = type("Stick", (), {"public": public})
check(uk.ships(tested, NEW, stick) == public, f"`sign` wants the new keys in {NEW}")
check(uk.left_behind(tested, NEW, [public["main"], uk.FIRST["first-main"]]) == [], f"signed with main and first-main, {NEW} reaches the PCs of every version: " + ", ".join(tested))
check(uk.left_behind(tested, "0.1.10", [uk.FIRST["first-main"]]) == [] and BAD in uk.left_behind({**tested, BAD: tested[BAD]}, NEW, [uk.FIRST["first-main"]]), f"and what is signed with first-main alone, like 0.1.10, does not reach {BAD}")
# --- the step after the commands, as every version has it: the boot files, and the versions and counts that 0.1.10's tests expect (11b29435). For the unit tests of DIR/take-back ---
listed(new, NEW)
test = new / "tests/test_boot_files.py"
text, places = test.read_text(), []
for old, count in ((r"(len\(lst\) == )8\b", 12), (r"(len\(lst\) == )7\b", 11), (r"(len\(lst\) == )6\b", 10), (r"(len\(lst\) == )9\b", 13), (r"(WellKnownKeys\.load\(\)\)\) == )8\b", 12), (r"(\W)8(?= entries, )", 12)):
    text, n = re.subn(old, rf"\g<1>{count}", text)
    places.append(n)
check(places == [1, 1, 1, 1, 1, 2], f"the counts in tests/test_boot_files.py go up by the {2 * 2} boot files of {BAD} and {NEW}, in {sum(places)} places")
test.write_text(text.replace('(newest, ("0.1.10",))', f'(newest, ("0.1.10",)), (newest, ("{BAD}",)), (newest, ("{NEW}",))'))

print(f"\n{'all as expected' if not bad else f'{bad} NOT as expected'}")
sys.exit(bool(bad))
