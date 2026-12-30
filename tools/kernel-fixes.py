#!/usr/bin/env python3
"""Write data/reference/kernel-fixes.json: which published repairs do the kernels of TGOS's releases lack? The list behind the check K-15 (src/tgos/policy/kernelfixes.py, D-340).

    git clone --depth 1 https://git.kernel.org/pub/scm/linux/security/vulns.git RECORDS          (about 700 MB)
    python3 -I tools/kernel-fixes.py --records RECORDS [--releases DIR] [--print]

For every kernel in data/reference/boot-files.json, and for the kernel of a pinned base that base-kernels.json next to it names (D-572), it counts the published flaws that the kernel project's CVE records give to this version, and puts each to the first later version of Linux that
repairs it. The day of that version is the day of its change log on kernel.org. DIR holds saved copies of those pages (v7.x.html, ...), for a run without a network. A flaw that no
finished version repairs yet is counted on the screen and not written: a list that asks for a repair that does not exist would refuse every PC.

Run it when a base changes, when a version is published, and before a verifier is updated. The list carries the day on which the records were taken; K-15 stops trusting an empty line after eight days.
Exit status: 0 written (or printed), 2 something could not be read, and then nothing is written.
"""
import argparse
import datetime
import importlib.util
import json
import re
import subprocess
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tgos.policy.bootfiles import load_base_kernels  # noqa: E402
from tgos.policy.kernelfixes import DEFAULT_LIST, FORMAT, KernelFixes  # noqa: E402

BOOT_FILES = DEFAULT_LIST.with_name("boot-files.json")
RECORDS, RELEASES = "https://git.kernel.org/pub/scm/linux/security/vulns.git", "https://cdn.kernel.org/pub/linux/kernel/"
ABOUT = ("Written by tools/kernel-fixes.py, not by hand. For each kernel of a TGOS release, and of a pinned base that base-kernels.json names: the later versions of Linux that were the first to repair published flaws which this kernel still has, the day "
         "each came out, and how many flaws. By the kernel project's CVE records and the version's number: a repair that was taken in early still counts as missing. `read` is the day of the records.")


def flaw_tool():
    spec = importlib.util.spec_from_file_location("kernel_flaws", Path(__file__).with_name("kernel-flaws.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kernel = flaw_tool()


def release_days(page: str) -> dict[tuple[int, ...], datetime.date]:
    """The finished versions of Linux that kernel.org's page of one series lists, with the day of each change log."""
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    found = re.findall(r'<a href="ChangeLog-([0-9]+(?:\.[0-9]+)+)">[^<]*</a>\s+([0-9]{2})-([A-Z][a-z]{2})-([0-9]{4}) ', page)
    return {kernel.number(v): datetime.date(int(year), months.index(month) + 1, int(d)) for v, d, month, year in found}


def first_repair(record: dict, version: tuple[int, ...], days: dict[tuple[int, ...], datetime.date]) -> tuple[int, ...] | None:
    """The first finished version after this one, by its day, that the record names as repaired. None: no finished version yet. A version without a day is not left out in silence: the pages are then
    older than the records, and the list would call a kernel repaired that is not."""
    later = set()
    for product in record["containers"]["cna"].get("affected", ()):
        for v in product.get("versions", ()):                             # repaired from "version" on, or, in some records, affected only below "lessThan"
            named = v.get("version") if v.get("status") == "unaffected" else v.get("lessThan")
            if v.get("versionType") != "git" and re.fullmatch(r"[0-9]+(\.[0-9]+)+", named or ""):
                later.add(kernel.number(named))
    later = {v for v in later if v > version and not kernel.affected(record, v)}
    if missing := later - set(days):
        raise ValueError(f"kernel.org's pages do not name Linux {'.'.join(map(str, min(missing)))}, which the CVE records name as repaired: the pages are older than the records")
    return min(later, key=lambda v: (days[v], v), default=None)


def lacks(records: list[dict], version: tuple[int, ...], days: dict) -> tuple[Counter, int]:
    """({version of Linux: how many flaws it is the first to repair}, how many flaws no version repairs yet)"""
    count, open_ = Counter(), 0
    for record in records:
        if kernel.affected(record, version):
            repair = first_repair(record, version, days)
            count[repair] += repair is not None
            open_ += repair is None
    return +count, open_


def build(records: list[dict], kernels: list[str], days: dict, read: datetime.date, commit: str) -> tuple[dict, dict[str, int]]:
    out, unrepaired = [], {}
    for name in kernels:
        version = kernel.number(name)
        version = version[:2] if version[2:] == (0,) else version          # Bazzite writes 7.4.0 for what kernel.org calls 7.4
        if version not in days:
            raise ValueError(f"kernel.org's pages do not name Linux {'.'.join(map(str, version))}, the version of {name}")
        count, unrepaired[name] = lacks(records, version, days)
        out.append({"kernel_version": name, "lacks_fixes": [{"fixed_in": ".".join(map(str, v)), "published": days[v].isoformat(), "flaws": n}
                                                            for v, n in sorted(count.items(), key=lambda one: (days[one[0]], one[0]))]})
    return {"format": FORMAT, "about": ABOUT, "read": read.isoformat(), "source": {"records": RECORDS, "commit": commit, "releases": RELEASES}, "kernels": out}, unrepaired


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--records", type=Path, required=True)
    ap.add_argument("--releases", type=Path)
    ap.add_argument("--print", action="store_true", dest="show", help="print the list and write nothing")
    ap.add_argument("--out", type=Path, default=DEFAULT_LIST)
    a = ap.parse_args(argv)
    try:
        git = subprocess.run(["git", "-C", str(a.records), "log", "-1", "--format=%H %ct"], capture_output=True, text=True, check=True).stdout.split()
        read = datetime.datetime.fromtimestamp(int(git[1]), datetime.timezone.utc).date()              # the records' own day, not the day of this run
        records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(a.records.glob("cve/published/*/CVE-*.json"))]
        if not records:
            raise ValueError(f"{a.records} has no records (cve/published/YEAR/CVE-*.json)")
        # D-572: a developer build starts the kernel of a new base before the list of boot files holds it, and K-15 is to know that kernel too
        bases, unread = load_base_kernels(BOOT_FILES.with_name("base-kernels.json"))
        if unread:
            raise ValueError(unread[0])
        kernels = sorted({e["kernel_version"] for e in json.loads(BOOT_FILES.read_text(encoding="utf-8"))["entries"]} | {k.kernel_version for k in bases},
                         key=lambda k: (kernel.number(k), k))
        days = {}
        for series in range(kernel.number(kernels[0])[0], kernel.number(kernels[-1])[0] + 2):          # the next first number too, once it is there
            try:
                page = (a.releases / f"v{series}.x.html").read_text() if a.releases else urllib.request.urlopen(f"{RELEASES}v{series}.x/", timeout=60).read().decode()
            except (FileNotFoundError, urllib.error.HTTPError) as exc:
                if series <= kernel.number(kernels[-1])[0] or getattr(exc, "code", 404) != 404:
                    raise
                continue
            days |= release_days(page)
        data, unrepaired = build(records, kernels, days, read, git[0])
        text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
        if a.show:
            print(text, end="")
        else:
            new = a.out.with_name(a.out.name + ".new")
            new.write_text(text, encoding="utf-8")
            if (problem := KernelFixes.load(new).problem):
                new.unlink()
                raise ValueError(f"the new list cannot be read again: {problem}")
            new.replace(a.out)
    except (OSError, ValueError, KeyError, IndexError, subprocess.CalledProcessError) as exc:
        print(f"kernel-fixes: {exc}", file=sys.stderr)
        return 2
    for one in data["kernels"]:
        fixes = one["lacks_fixes"]
        print(f"{one['kernel_version']}: " + (f"{sum(f['flaws'] for f in fixes)} flaws repaired since, first in Linux {fixes[0]['fixed_in']} of {fixes[0]['published']}, last in {fixes[-1]['fixed_in']} of "
                                              f"{fixes[-1]['published']}" if fixes else "no repair is missing") + f"; {unrepaired[one['kernel_version']]} that no finished version repairs yet", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
