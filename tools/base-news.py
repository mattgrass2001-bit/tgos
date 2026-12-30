#!/usr/bin/python3
"""Has Bazzite published a newer image than the one that TGOS is built on, and what does its kernel repair? (E-549)

    python3 -I tools/base-news.py [--records RECORDS]

The pinned bases stand in lab/bases.sh. This asks the registry which image `stable` names today, for the desktop and the NVIDIA edition, and compares version, date and kernel. It also names the
kernel of Bazzite's `testing`, when that is another one: it may be the next, and the newest version of the kernel project itself (kernel.org), from which Bazzite's kernel is made. A few seconds, nothing is kept or changed. RECORDS is a clone of the kernel project's CVE records (`git clone --depth 1
https://git.kernel.org/pub/scm/linux/security/vulns.git`, about 700 MB). With it, the published flaws are counted that the pinned kernel has and the newer one does not. That count knows no
configuration: flaws of parts that the kernel is built without are in it. tools/kernel-flaws.py tells them apart, for an unpacked base.

tools/new-base.py puts the newer base under TGOS. A workflow on GitHub runs this once a day and keeps one open issue as long as there is a newer base (.github/workflows/base-news.yml, D-342).

What the registry says about an image is Bazzite's word (its labels). Before a base is used, the build checks Universal Blue's signature (docs/build-and-test.md, "Changing the base").

Exit status: 0 the pinned bases are what `stable` names today, or builds of `testing` that `stable` has not reached (D-619), 1 it names another image (a newer one, or an older one when Bazzite took a version back), 2 it could not be found out.
A pinned base is compared with `stable` only. While it is a build of `testing`, only an image of `stable` that was made later gives 1: a newer build of `testing` gives 0, and so does a `stable` that goes
back to an image older than the base, so the workflow opens no issue for either (KI-776). Both are still printed: the image that `stable` names, and the build that `testing` names when its kernel is another than `stable`'s.
"""
import argparse
import datetime
import importlib.util
import json
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base, kernel = load("unpack-base"), load("kernel-flaws")
KERNELS = "https://www.kernel.org/releases.json"
DIGEST, NAME = re.compile(r"sha256:[0-9a-f]{64}"), re.compile(r"[0-9A-Za-z._+~-]{1,128}")      # what others say gets into an issue here and, by tools/new-base.py, into a shell script


def about(registry, name: str) -> dict:
    """What the registry says about the image with this digest or tag."""
    with registry.open("manifests", name) as answer:
        digest, manifest = answer.headers["Docker-Content-Digest"], json.load(answer)
    with registry.open("blobs", manifest["config"]["digest"]) as answer:
        labels = json.load(answer)["config"]["Labels"]
    made, version, linux = datetime.datetime.fromisoformat(labels["org.opencontainers.image.created"]), labels["org.opencontainers.image.version"], labels["ostree.linux"]
    if not (DIGEST.fullmatch(digest) and NAME.fullmatch(version) and NAME.fullmatch(linux)):
        raise ValueError(f"what the registry says about {name[:80]} is not a digest, a version and a kernel")
    return {"digest": digest, "version": version, "made": made, "kernel": linux}


def kernels() -> dict:
    """The newest finished versions of Linux by kernel.org: {(7, 3): (version, day, whether the series has ended)}. The first of a new series stands there as `mainline` until its first repairs come."""
    with urllib.request.urlopen(KERNELS, timeout=30) as answer:
        listed = json.load(answer)["releases"]
    finished = [(kernel.number(r["version"]), r["version"], r["released"]["isodate"], r["iseol"] is True) for r in listed if r["moniker"] in ("mainline", "stable", "longterm")
                and re.fullmatch(r"[0-9]+(\.[0-9]+)+", r["version"]) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", r["released"]["isodate"])]
    return {number[:2]: tuple(rest) for number, *rest in sorted(finished)}


def upstream(ours: str, listed: dict) -> str:
    """How far the kernel of the pinned base is behind the kernel project."""
    number = kernel.number(ours)
    if number[:2] not in listed:
        return f"Linux {number[0]}.{number[1]}, the series of TGOS's kernel, is not listed by kernel.org anymore: it gets no more repairs"
    version, day, ended = listed[number[:2]]
    behind = (kernel.number(version) + (0,))[2] - (number + (0,))[2]
    return (f"the kernel project's newest {number[0]}.{number[1]} is {version} of {day}; TGOS's kernel is " + (f"{behind} version{'s' * (behind != 1)} behind" if behind > 0 else "that one")
            + ("; the series has ended and gets no more repairs" if ended else ""))


def repaired(records: Path, old: str, new: str) -> Counter:
    """How many published flaws the kernel OLD has and NEW does not, for each group of kernel-flaws.py."""
    old, new, count, read = kernel.number(old), kernel.number(new), Counter(), 0
    for path in records.glob("cve/published/*/CVE-*.json"):
        record, read = json.loads(path.read_text(encoding="utf-8")), read + 1
        if kernel.affected(record, old) and not kernel.affected(record, new):
            count[kernel.group(sorted({f for p in record["containers"]["cna"]["affected"] for f in p.get("programFiles", ())}))] += 1
    if not read:
        raise ValueError(f"{records} has no records (cve/published/YEAR/CVE-*.json)")
    return count


def main(argv: list[str] | None = None, now: datetime.datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--records", type=Path)
    records, newer = parser.parse_args(argv).records, False
    now = now or datetime.datetime.now(datetime.UTC)

    def age(image: dict) -> str:
        days = (now - image["made"]).days
        return f"{days} day{'s' * (days != 1)} old"
    try:
        for variant in ("desktop", "nvidia"):
            repo, digest = base.pinned(variant)
            registry = base.Registry(repo)
            pinned, today = about(registry, digest), about(registry, "stable")
            line = f"{variant}: TGOS is built on Bazzite {pinned['version']} (kernel {pinned['kernel']}, {age(pinned)})"
            if today["digest"] == digest:
                print(f"{line}, which is `stable` today")
            elif today["made"] <= pinned["made"] and pinned["version"].startswith("testing-"):    # D-619: nothing was taken back, `stable` has not come this far yet
                print(f"{line}, a build of Bazzite's `testing` branch. `stable` is older today: {today['version']} (kernel {today['kernel']}, {age(today)}), {today['digest']}")
            elif today["made"] <= pinned["made"]:
                print(f"{line}, and `stable` names an older image today: {today['version']}, {today['digest']}. Bazzite may have taken a version back; find out why")
                newer = True
            else:
                print(f"{line}. NEWER: {today['version']} (kernel {today['kernel']}, {age(today)}), {today['digest']}")
                newer = True
                if today["kernel"] == pinned["kernel"]:
                    print("  the kernel is the same; other packages can still bring repairs")
                elif kernel.number(today["kernel"]) == kernel.number(pinned["kernel"]):
                    print("  the kernel is another build of the same version; what Bazzite changed in it stands in no record of the kernel project")
                elif records:
                    count = repaired(records, pinned["kernel"], today["kernel"])
                    print(f"  its kernel repairs {count.total()} published flaws: " + ", ".join(f"{count[g]} in the group \"{g}\"" for g in kernel.GROUPS))
            if (coming := about(registry, "testing"))["kernel"] != today["kernel"]:
                print(f"  Bazzite's `testing` ({coming['version']}) has kernel {coming['kernel']}")
    except (Exception, SystemExit) as e:                                         # whatever goes wrong must not look like exit status 1, "there is a newer one"
        print(f"base-news: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    try:
        print(upstream(pinned["kernel"], kernels()))
    except Exception as e:                                                       # only the second question: what the registry said stands
        print(f"base-news: kernel.org: {type(e).__name__}: {e}", file=sys.stderr)
    return int(newer)


if __name__ == "__main__":
    sys.exit(main())
