#!/usr/bin/python3
"""Has Bazzite published a newer image than the one that TGOS is built on, and what does its kernel repair? (E-549)

    python3 -I tools/base-news.py [--records RECORDS]

The pinned bases stand in lab/bases.sh. This asks the registry which image `stable` names today, for the desktop and the NVIDIA edition, and compares version, date and kernel. It also names the
kernel of Bazzite's `testing`, when that is another one: it may be the next. A few seconds, nothing is kept or changed. RECORDS is a clone of the kernel project's CVE records (`git clone --depth 1
https://git.kernel.org/pub/scm/linux/security/vulns.git`, about 700 MB). With it, the published flaws are counted that the pinned kernel has and the newer one does not. That count knows no
configuration: flaws of parts that the kernel is built without are in it. tools/kernel-flaws.py tells them apart, for an unpacked base.

What the registry says about an image is Bazzite's word (its labels). Before a base is used, the build checks Universal Blue's signature (docs/build-and-test.md, "Changing the base").

Exit status: 0 the pinned bases are the newest, 1 there is a newer one, 2 it could not be found out.
"""
import argparse
import datetime
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base, kernel = load("unpack-base"), load("kernel-flaws")


def about(registry, name: str) -> dict:
    """What the registry says about the image with this digest or tag."""
    with registry.open("manifests", name) as answer:
        digest, manifest = answer.headers["Docker-Content-Digest"], json.load(answer)
    with registry.open("blobs", manifest["config"]["digest"]) as answer:
        labels = json.load(answer)["config"]["Labels"]
    made = datetime.datetime.fromisoformat(labels["org.opencontainers.image.created"])
    return {"digest": digest, "version": labels["org.opencontainers.image.version"], "made": made, "kernel": labels["ostree.linux"]}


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
            elif today["made"] <= pinned["made"]:
                print(f"{line}, and `stable` names an older image today: {today['version']}. Bazzite may have taken a version back; find out why")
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
    return int(newer)


if __name__ == "__main__":
    sys.exit(main())
