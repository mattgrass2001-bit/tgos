"""K-15 (TGOS-K-15, D-340): does the kernel that was started lack repairs that are published?

data/reference/kernel-fixes.json names, for each kernel that a TGOS release started, the later versions of Linux that repaired published flaws which
that kernel still has, with the day each version came out. tools/kernel-fixes.py writes it from the kernel project's own CVE records and the dates on
kernel.org. The kernel is the one that the firmware measured: the Authenticode digest in PCR 4, looked up in boot-files.json, with or without TGOS's
protected entry.

What it says and what it does not:
- It goes by the version's number. A repair that the kernel's makers took in early still counts as missing, and a flaw without a CVE is not there.
- It does not say that a missing repair can be used against this PC. Many of the flaws lie in parts that TGOS has closed, or that need a device.
- A list knows only what was published when it was read. Behind MAX_AGE days it says nothing about a kernel that it finds no fault with: from 7.3.3 to
  7.3.11, a newer Linux with repairs came out after four to eight days each time. So a PC that takes no updates ends with "unknown" and never with a pass.
- It speaks of the kernel that the boot path ends with. When MB-2 finds something else on that path, another kernel may run, and K-15 is "unknown".
K-15 is shown and not counted. A relying party can set a limit of its own: `tgos verify-result --require-fixes DAYS` (missing_fixes_problems()).
"""
from __future__ import annotations

import datetime
import hashlib
import re
from dataclasses import dataclass, replace
from pathlib import Path

from ..evidence import strict_json_loads
from .bootfiles import DEFAULT_BOOT_FILES, DEPLOYMENT_BOOT_FILES, boot_files_for, is_there, local_boot_files_sources, pinned_or

FORMAT = "tgos-kernel-fixes-1"
NAME = "kernel-fixes.json"
DEFAULT_LIST = DEFAULT_BOOT_FILES.with_name(NAME)
MAX_AGE = 8                   # days a list may be old and still say "nothing is missing"
MAX_KERNELS, MAX_FIXES = 200, 200
UPDATE_DAYS = 30              # D-381: so long, a published repair is normally on its way: Bazzite had them after 2 to 23 days, and a TGOS version took 6 to 12 more
LISTED = 8                    # versions with missing repairs that K-15's evidence names, the oldest first
_VERSION = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,4}){1,2}")
_KVER = re.compile(r"[0-9A-Za-z._+~-]{1,128}")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def day(text: object) -> datetime.date:
    """A day written as YYYY-MM-DD, and nothing else; ValueError otherwise."""
    if not isinstance(text, str) or not _DAY.fullmatch(text):
        raise ValueError("not a day written as YYYY-MM-DD")
    return datetime.date.fromisoformat(text)


@dataclass(frozen=True)
class Fixes:
    """A later version of Linux and how many published flaws of the kernel it is the first to repair."""
    fixed_in: str
    published: datetime.date
    flaws: int


def _fixes(raw: object) -> Fixes:
    if not isinstance(raw, dict) or not isinstance(raw.get("fixed_in"), str) or not _VERSION.fullmatch(raw["fixed_in"]):
        raise ValueError("a fix does not name the version of Linux that has it")
    flaws = raw.get("flaws")
    if type(flaws) is not int or not 0 < flaws < 1_000_000:
        raise ValueError("a fix does not say how many flaws it repairs")
    return Fixes(raw["fixed_in"], day(raw.get("published")), flaws)


@dataclass
class KernelFixes:
    """The list: what each kernel lacks, and the day the records were read. `problem`: why there is none (then it knows nothing). `beside`: which
    other list that the judge uses cannot be read, and why: it may know of more (D-466)."""
    kernels: dict[str, tuple[Fixes, ...]]
    read: datetime.date | None = None
    label: str = ""
    problem: str = ""
    beside: str = ""

    @classmethod
    def load(cls, path: Path | str) -> "KernelFixes":
        """One file. A file that cannot be read, or with one line that is not of this form, is no list: a kernel's missing repairs must not get lost."""
        path = Path(path)
        try:
            blob = path.read_bytes()
            data = strict_json_loads(blob.decode("utf-8"))           # of two 'lacks_fixes' one would be lost (D-466)
            if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("kernels"), list):
                raise ValueError(f"not a {FORMAT} file")
            kernels: dict[str, tuple[Fixes, ...]] = {}
            if len(data["kernels"]) > MAX_KERNELS:
                raise ValueError(f"more than {MAX_KERNELS} kernels")
            for raw in data["kernels"]:
                name = raw.get("kernel_version") if isinstance(raw, dict) else None
                if not isinstance(name, str) or not _KVER.fullmatch(name) or name in kernels:
                    raise ValueError("a kernel without a name of its own")
                lacks = raw.get("lacks_fixes")
                if not isinstance(lacks, list) or len(lacks) > MAX_FIXES:
                    raise ValueError(f"'lacks_fixes' of {name} is not a list of at most {MAX_FIXES}")
                kernels[name] = tuple(sorted(map(_fixes, lacks), key=lambda f: (f.published, f.fixed_in)))
            read = day(data.get("read"))
        except FileNotFoundError:
            if is_there(path):
                return cls({}, None, f"{path.name} (unreadable)", "it is a link to nothing")
            return cls({}, None, f"{path.name} (missing)", "it is missing")
        except (OSError, ValueError, RecursionError) as exc:
            return cls({}, None, f"{path.name} (unreadable)", str(exc) if type(exc) is ValueError else type(exc).__name__)
        return cls(kernels, read, f"{path.name} (read on {read}, SHA-256 {hashlib.sha256(blob).hexdigest()[:16]}...)")


def kernel_fixes_for(wk, kernel: str = "") -> KernelFixes:
    """The list that travels with a WellKnownKeys `wk`: an explicit `wk.kernelfixes`, else the one beside its shim list, else the default copy. With the
    default copy on a booted ostree system, the newest list of the installed versions that names `kernel` (none does: the newest): a version that was put aside for
    a newer one is judged by what the newer one knows. So one of them that is there and cannot be read is named in `beside`: it may be the newest."""
    explicit = getattr(wk, "kernelfixes", None)
    if isinstance(explicit, KernelFixes):
        return explicit
    path = pinned_or(wk, NAME, DEFAULT_LIST)
    lists, damaged = [KernelFixes.load(path)], []
    if path.resolve() == DEFAULT_LIST.resolve():
        others = [p.with_name(NAME) for p in local_boot_files_sources()]
        lists += map(KernelFixes.load, others)
        names = ["running version", *(f"installed version {p.parents[len(Path(DEPLOYMENT_BOOT_FILES).parts) - 1].name:.16}" for p in others)]
        damaged = [f"the one of the {name}: {one.problem}" for name, one, p in zip(names, lists, [path, *others]) if one.problem and is_there(p)]
    best = max(lists, key=lambda one: (kernel in one.kernels, one.read is not None, one.read or datetime.date.min))
    return replace(best, beside=damaged[0]) if damaged and not best.problem else best


def _days(n: int) -> str:
    return "1 day" if n == 1 else f"{n} days"


def overdue(lacks: tuple[Fixes, ...], read: datetime.date, now: datetime.date) -> bool | None:
    """Has a repair, or with none missing a newer list, been due for longer than updates normally take (D-381)? None: this PC's day is before the list's,
    so nobody can tell. Only the dashboard's words use it, no status does."""
    return None if (now - read).days < -1 else (now - (lacks[0].published if lacks else read)).days > UPDATE_DAYS


def kernel_fixes_check(mb, boot_path, wk, now: datetime.date):
    """K-15 on the day `now` of whoever judges."""
    from .checks import NA, PASS, UNKNOWN, WARN, Check
    title, req, shown = "Kernel has the published security fixes (shown, not counted)", "TGOS-K-15", " Shown, not counted (D-340)."

    def said(status: str, detail: str, remedy: str = "", evidence: dict | None = None) -> Check:
        return Check("K-15", title, status, "measured", detail + shown, remedy, req, evidence or {})
    kernel = getattr(boot_path, "kernel", None)
    if kernel is None or mb.bootloader != "grub" or mb.kernel_loads != 1:
        return said(NA, "The boot path shows no single kernel that GRUB started, so there is none to look up (K-1 and MB-2 judge the path).")
    names = sorted({e.kernel_version for e in boot_files_for(wk).kernels(kernel.sha256)})
    listed = kernel_fixes_for(wk, names[0] if names else "")
    evidence = {"kernel_version": None, "reference": listed.label, "list_read": listed.read and listed.read.isoformat()}
    if len(names) != 1:
        return said(UNKNOWN, f"The kernel that was started (PCR 4 Authenticode {kernel.sha256[:16]}...) is not one of a TGOS release, so TGOS cannot say which "
                    "repairs it has.", "Nothing is needed for the verdict: K-15 is not counted. Keep the kernel of this system up to date.",
                    evidence | {"kernel_authenticode_sha256": kernel.sha256})
    name = evidence["kernel_version"] = names[0]
    if boot_path.problems:
        return said(UNKNOWN, f"GRUB started the kernel {name}, but MB-2 does not accept the way this PC started, so TGOS does not say which kernel runs now.",
                    "Nothing is needed for K-15: it is not counted. MB-2 says what it found and what to do.", evidence)
    if listed.problem or name not in listed.kernels:
        why = f"cannot be used: {listed.problem}" if listed.problem else f"does not name the kernel {name}"
        return said(UNKNOWN, f"TGOS's list of kernel repairs ({listed.label}) {why}.",
                    "Nothing is needed for the verdict: K-15 is not counted. Update TGOS, or the verifier's copy of data/reference/kernel-fixes.json.", evidence)
    lacks, age = listed.kernels[name], (now - listed.read).days
    evidence |= {"lacks_fixes": [{"fixed_in": f.fixed_in, "published": f.published.isoformat(), "flaws": f.flaws} for f in lacks[:LISTED]],
                 "fix_count": len(lacks), "flaw_count": sum(f.flaws for f in lacks)}
    if listed.beside:
        evidence["lists_unread"] = [listed.beside]
        if not lacks:                    # without "overdue": --require-fixes does not take it for a list that is only old
            return said(UNKNOWN, f"The kernel that was started, {name}, lacks none of the published repairs that TGOS's list of {listed.read} knows. Another list "
                        f"of such repairs that is used here cannot be read ({listed.beside}), and it may know of more.",
                        "Nothing is needed for the verdict: K-15 is not counted. An update of the system that holds that list replaces it.", evidence)
    late = {"overdue": overdue(lacks, listed.read, now)}                     # goes again when the record of the start proves nothing (checks.take_back)
    if not lacks:
        if not -1 <= age <= MAX_AGE:
            return said(UNKNOWN, f"TGOS's list of kernel repairs was read on {listed.read}, {_days(age)} ago, and knew of none that the kernel {name} lacks. A list that "
                        "old cannot say what is missing today." if age > 0 else
                        f"TGOS's list of kernel repairs carries the day {listed.read}, and this PC's clock says {now}: one of the two is wrong.",
                        "Nothing is needed for the verdict: K-15 is not counted. Look for an update of TGOS, and check this PC's date.", evidence | late)
        return said(PASS, f"The kernel that was started, {name}, lacks none of the published repairs that TGOS's list knows (read on {listed.read}).", "", evidence)
    first, more = lacks[0], len(lacks) - 1
    return said(WARN, f"The kernel that was started, {name}, lacks published repairs: the first came out with Linux {first.fixed_in} on {first.published}"
                + (f", and {more} later version{'s' * (more > 1)} brought more" if more else "")
                + f". The kernel project's records name {evidence['flaw_count']} flaws (list read on {listed.read}). "
                + (f"Another list of such repairs that is used here cannot be read ({listed.beside}) and may know of more. " if listed.beside else "") + "That goes by the version's number: repairs taken in early are "
                "not seen, and many of the flaws lie in parts that TGOS closes or that need a certain device. A program that uses one of the others could switch protections off "
                "after an honest start, which no measurement of the start shows.",
                "Nothing is needed for the verdict: K-15 is not counted. Install the updates of this system (`sudo bootc upgrade` asks for one now).", evidence | late)


# --- a relying party's own limit: tgos verify-result --require-fixes DAYS ------------------------------------------------------------------------------------
def _lacks(check: dict, count: str) -> list[tuple[datetime.date, str]]:
    """(day, version) of each repair that a signed SB-5 or K-15 says is missing; ValueError when the evidence does not name every one."""
    evidence = check.get("evidence") if isinstance(check.get("evidence"), dict) else {}
    lacks, number = evidence.get("lacks_fixes"), evidence.get(count)
    if not isinstance(lacks, list) or type(number) is not int or number < 0 or len(lacks) != min(number, LISTED):
        raise ValueError("does not say which repairs are missing")
    out = []
    for one in lacks:
        if not isinstance(one, dict) or not isinstance(one.get("fixed_in"), str):
            raise ValueError("names a repair without its version")
        out.append((day(one.get("published")), one["fixed_in"][:60]))
    return out


def missing_fixes_problems(checks: list, days: int, tpm_bound: frozenset | set | tuple, now: datetime.date) -> list[str]:
    """Why a signed result does not show that the kernel (K-15) and the boot loader (SB-5) have every repair that was published more than `days` days before
    `now`; [] when it does. Anything that is missing, unreadable or judged from the attester's own word is a problem."""
    problems = []
    for cid, what, count in (("K-15", "the kernel", "fix_count"), ("SB-5", "the boot loader", "advisory_count")):
        found = [c for c in checks if isinstance(c, dict) and c.get("id") == cid]
        if len(found) != 1:
            problems.append(f"{cid} is in the result {len(found)} times, and --require-fixes needs it once" + (" (verifiers before 0.9 do not have it)" if cid == "K-15" and not found else ""))
            continue
        c = found[0]
        # K-15 is unknown for nothing but the list's age: `days` decides that here. (Without "overdue" the record of the start proved nothing, see checks.take_back.)
        old_and_none = cid == "K-15" and c.get("status") == "unknown" and isinstance(c.get("evidence"), dict) and c["evidence"].get("fix_count") == 0 and "overdue" in c["evidence"]
        if c.get("status") not in ("pass", "warn") and not old_and_none:
            problems.append(f"{cid} is {str(c.get('status'))[:40]!r}: which repairs {what} lacks is not known")
            continue
        if c.get("basis") not in tpm_bound:
            problems.append(f"{cid} rests on {str(c.get('basis'))[:40]!r}, which the TPM does not bind (D-023, D-128)")
            continue
        try:
            lacks = _lacks(c, count)
            if c["evidence"].get("lacks_fixes_unread_in" if cid == "SB-5" else "lists_unread"):
                raise ValueError("names a list of repairs that the verifier could not read")
            if cid == "SB-5" and c["evidence"][count] > LISTED:           # K-15 names the oldest first; SB-5's order is the list's
                raise ValueError(f"names only {LISTED} of {c['evidence'][count]} missing repairs")
            read = day(c["evidence"].get("list_read")) if cid == "K-15" else None
        except ValueError as exc:
            problems.append(f"{cid} {exc}")
            continue
        if read is not None and not -1 <= (now - read).days <= days:
            problems.append(f"the verifier's list of kernel repairs is of {read}, " + (f"older than {_days(days)}, so it cannot say what is missing" if read < now else "a day that has not come yet"))
        late = min((one for one in lacks if (now - one[0]).days > days), default=None)
        if late:
            problems.append(f"{what} lacks repairs that came out on {late[0]} with {late[1]}, more than {_days(days)} ago ({cid})")
    return problems
