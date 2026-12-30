#!/usr/bin/env python3
"""Put a newer Bazzite under TGOS in one step: everything about a new base that needs no person and no virtual machine (D-342).

    python3 -I tools/new-base.py VERSION [--tag stable] [--records RECORDS] [--keep DIR]

VERSION is the TGOS version that is to stand on it, for example 0.9.0. The step takes the image that the tag names today, for the desktop and for the NVIDIA edition, and stops when the two are not
the same Bazzite with the same kernel, or are not newer than the pinned ones. Then it changes this checkout:

    lab/bases.sh                          the two digests
    data/reference/base-kernels.json      the kernel of both images, when the list of boot files does not hold it yet (tools/bootfiles.py, D-572); without the kernel the build stops.
                                          Nothing is added to boot-files.json: the base's own initramfs is no file of TGOS (D-571). Entries that only VERSION names and
                                          that were never published still go from it (below)
    data/reference/kernel-modules.json    the kernel's modules (tools/kernelmodules.py)
    tests/fixtures/kernel/                two of the three tables of a kernel that is new here (evidence/fixes/real-pc/kernel/tables.py)
    data/reference/kernel-fixes.json      the published repairs that the kernels lack, with --records (tools/kernel-fixes.py)

and prints what is left: the lines for lab/github/request.txt that compare the two bases and boot the new kernel with every parameter, and what a person has to read. Entries that an earlier build or base left for
the same VERSION, which was never published, go; from an entry that another version has too, only VERSION goes. lab/bases.sh is written last: when the step fails before that, it can be started again. Nothing is committed. About ten GB are read and not kept. Whether Universal Blue signed the images is checked by the build (lab/bases.sh).

`--tag testing` takes Bazzite's trial version: only for a flaw that cannot wait, and never without the full tests. `--tag` also takes the tag of one day, such as `testing-45.20261229`, for example when
the moving tag names two different builds for the two editions. Needs git, the program `zstd`, and `objdump` for the tables.
Exit status: 0 done, 1 there is nothing newer, 2 something went wrong; the files that were changed are then named by `git status`.
"""
import argparse
import datetime
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from tgos.evidence import strict_json_loads  # noqa: E402

BASES, TABLES, FIXTURES = REPO / "lab/bases.sh", REPO / "evidence/fixes/real-pc/kernel/tables.py", REPO / "tests/fixtures/kernel"
IMAGES = {"desktop": ("DESKTOP_BASE", "tgos"), "nvidia": ("NVIDIA_BASE", "tgos-nvidia")}


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


news = load("base-news")


def newest(tag: str) -> tuple[dict, dict]:
    """What is pinned and what the tag names today, for each edition: {variant: about()}, with the repository."""
    pinned, today = {}, {}
    for variant in IMAGES:
        repo, digest = news.base.pinned(variant)
        registry = news.base.Registry(repo)
        pinned[variant], today[variant] = ({**news.about(registry, name), "repo": repo} for name in (digest, tag))
    return pinned, today


def refusal(pinned: dict, today: dict) -> str:
    """Why these two images cannot be the new base; empty when they can."""
    one, other = today["desktop"], today["nvidia"]
    if len(new := [v for v in IMAGES if today[v]["digest"] != pinned[v]["digest"]]) == 1:
        return f"only one edition has a new image today ({new[0]}). Bazzite publishes them one after the other: try again later"
    if (one["version"], one["kernel"]) != (other["version"], other["kernel"]):
        return f"the two editions are not the same Bazzite today: {one['version']} with {one['kernel']}, and {other['version']} with {other['kernel']}. Bazzite publishes them one after the other: try again later"
    older = [v for v in IMAGES if today[v]["made"] <= pinned[v]["made"] or news.kernel.number(today[v]["kernel"]) < news.kernel.number(pinned[v]["kernel"])]
    return f"the image or its kernel is older than the pinned one ({', '.join(older)}): Bazzite may have taken a version back; find out why" if older else ""


def with_bases(text: str, today: dict) -> str:
    """lab/bases.sh with the new digests, and with the version in its first lines."""
    for variant, (name, _) in IMAGES.items():
        text, n = re.subn(rf"^({name}=.*?ghcr\.io/{re.escape(today[variant]['repo'])}@)sha256:[0-9a-f]{{64}}", lambda m: m[1] + today[variant]["digest"], text, flags=re.M)
        if n != 1:
            raise ValueError(f"lab/bases.sh has no line {name}=")
    kernel = today["desktop"]["kernel"].split(".fc")[0]
    text, n = re.subn(r"\(Bazzite [^,)]+, kernel [^:)]+(: [^)]*)?\)", lambda _: f"(Bazzite {today['desktop']['version']}, kernel {kernel}.)", text, count=1)
    if n != 1:
        raise ValueError("lab/bases.sh does not say which Bazzite it names")
    return text


def without_earlier(lst: dict, key: str, version: str) -> tuple[int, list[str]]:
    """Take the entries out that only this version names: it was never published, and what stands in its new base is read anew. An entry with something published or withdrawn stays. In an entry that
    another version names too, only the name goes. The answer: how many went, and the kernels of the shared ones."""
    gone = [e for e in lst[key] if e["releases"] == [version] and not (e.get("published_images") or e.get("withdrawn") or e.get("withdrawn_modules"))]
    lst[key] = [e for e in lst[key] if e not in gone]
    shared = [e for e in lst[key] if version in e["releases"] and len(e["releases"]) > 1]
    for e in shared:
        e["releases"] = [r for r in e["releases"] if r != version]
    return len(gone), sorted({e["kernel_version"] for e in shared})


def tags() -> str:
    return subprocess.run(["git", "-C", str(REPO), "ls-remote", "--tags", "origin"], capture_output=True, text=True, check=True, timeout=60).stdout


def last_published(tested: list[str]) -> tuple[str, str]:
    """The newest version with a tag, because GitHub's machines take a version's bases from there, and what is to be said about it."""
    newest = max(tested, key=news.kernel.number)
    try:
        known = set(re.findall(r"refs/tags/v([0-9.]+)$", tags(), re.M))
    except (OSError, subprocess.SubprocessError):
        return newest, f"   ({newest} must have a tag for this, which could not be looked up)"
    last = max((v for v in tested if v in known), key=news.kernel.number, default=newest)
    return last, "" if last in known and last == newest else f"   ({newest} has no tag yet, and the comparison takes a version's bases from its tag)"


def requests(last: str, today: dict, parts: int = 2) -> list[str]:
    """The lines for lab/github/request.txt, each for one of GitHub's machines. LAST: the version whose base the new one is compared with."""
    digest, kernel = today["desktop"]["digest"].removeprefix("sha256:"), today["desktop"]["kernel"].split("-")[0]
    return [f"bases compare-bases {last}", *(f"sweep-{kernel}-{maker}-{i} sweep {digest} {maker} {i} {parts}" for maker in ("intel", "amd") for i in range(1, parts + 1))]


def run(*command) -> None:
    print("$", *(str(c).removeprefix(f"{REPO}/") for c in command[2:] if c != "-I"), flush=True)
    subprocess.run([str(c) for c in command], check=True, cwd=REPO)


def changed() -> list[str]:
    """The files that differ from the last commit, new ones too: a new table or a list that is left out of the commit fails only on GitHub."""
    try:
        said = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True, check=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return ["could not be looked up: run `git status`"]
    return [f"{line[3:]}{' (new: git add)' * line.startswith('??')}" for line in said.splitlines()]


def tables(folder: Path, kernel: str, reference: str) -> None:
    """The two tables that are read out of the kernel's files; the third needs a VM for each word (the sweep)."""
    short = f"the base {reference[:reference.index('sha256:') + 7 + 12]}"
    run(sys.executable, "-B", TABLES, "fetch", folder, reference)
    run(sys.executable, "-B", TABLES, "unpack", folder)
    for kind, name in (("early", "early-words"), ("initcalls", "initcalls")):
        run(sys.executable, "-B", TABLES, kind, folder, FIXTURES / f"{name}-{kernel}.tsv", kernel, short)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("version")
    parser.add_argument("--tag", default="stable")
    parser.add_argument("--records", type=Path)
    parser.add_argument("--keep", type=Path, help="keep the kernel's files in this folder")
    a = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", a.version):
        parser.error("VERSION is not of the form N.N.N")
    tested = json.loads((REPO / "release/tested-images.json").read_text())
    if a.version in tested:
        parser.error(f"{a.version} is tested or published already, on the base that it has")
    try:
        if a.records and not any(a.records.glob("cve/published/*/CVE-*.json")):
            raise ValueError(f"{a.records} has no records (cve/published/YEAR/CVE-*.json)")
        pinned, today = newest(a.tag)
        if all(pinned[v]["digest"] == today[v]["digest"] for v in IMAGES):
            print(f"nothing to do: TGOS is built on what `{a.tag}` names today, Bazzite {today['desktop']['version']} with kernel {today['desktop']['kernel']}")
            return 1
        if why := refusal(pinned, today):
            raise ValueError(why)
        kernel, references = today["desktop"]["kernel"], {v: f"ghcr.io/{today[v]['repo']}@{today[v]['digest']}" for v in IMAGES}
        print(f"Bazzite {pinned['desktop']['version']} with {pinned['desktop']['kernel']} -> {today['desktop']['version']} with {kernel}, made {today['desktop']['made']:%Y-%m-%d %H:%M} UTC")
        bases = with_bases(BASES.read_text(), today)
        for name, key in (("boot-files", "entries"), ("kernel-modules", "kernels")):
            path = REPO / f"data/reference/{name}.json"
            lst = strict_json_loads(path.read_text())          # of a key that stands twice, one value would be lost here (D-466)
            gone, shared = without_earlier(lst, key, a.version)
            if gone or shared:
                path.write_text(json.dumps(lst, indent=2) + "\n")
                print(f"{name}.json: {gone} entries of an earlier build or base for {a.version} are gone")
            for other in shared:
                print(f"{name}.json: {a.version} no longer stands in the entry of {other}, which other versions have too. Look whether the earlier base brought something into it that they do not have")
        for variant, (_, image) in IMAGES.items():
            run(sys.executable, "-I", REPO / "tools/bootfiles.py", "add", "--image", image, "--release", a.version, "--base", references[variant], "--registry", references[variant], "--only-a-new-kernel")
            run(sys.executable, "-I", REPO / "tools/kernelmodules.py", "add", "--image", image, "--release", a.version, references[variant])
        new = not all((FIXTURES / f"{kind}-{kernel}.tsv").exists() for kind in ("early-words", "initcalls"))
        if new:
            with tempfile.TemporaryDirectory() as folder:
                tables(a.keep or Path(folder), kernel, references["desktop"])
        if a.records:
            run(sys.executable, "-I", REPO / "tools/kernel-fixes.py", "--records", a.records)
        BASES.write_text(bases)
    except (Exception, SystemExit) as e:
        print(f"new-base: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    swept = (FIXTURES / f"param-effects-{kernel}.tsv").exists()
    print("\nChanged in this checkout:", *(f"   {line}" for line in changed()), sep="\n")
    print(f"\nLeft to do (docs/build-and-test.md, \"Changing the base\"):\n\n1. On a wip/ branch, in lab/github/request.txt ({datetime.date.today()}):\n")
    last, note = last_published(tested)
    print("\n".join([*(f"   {line}" for line in requests(last, today)[:1 if swept else None]), *[note] * bool(note)]))
    left = ["Read what the comparison names, and the kernel's change log. The comparison's awaited.txt says whether a repair that TGOS waits for came with this base (tools/awaited-repairs.py). For ARRIVED, PARTLY, "
            "LOOK AGAIN or COULD NOT BE FOUND OUT, its line names the page that says what to do.", *["tools/kernel-fixes.py, with a clone of the CVE records."] * (not a.records), "As root, with podman: the packages of the everyday programs, written anew for this base (packaging/apps/README.md). The build stops until they fit.",
            "The unit tests, then a pull request into dev.", "In the lines of the build: each `own-name: NOTE`, `quiet-start: NOTE`, `tidy.py: NOTE` and `packaging/xwayland: NOTE`."]
    print("\n" + "\n".join(f"{n}. {what}" for n, what in enumerate(left, 2)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
