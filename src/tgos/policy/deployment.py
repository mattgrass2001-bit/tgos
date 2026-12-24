"""K-11: which deployment a TGOS Protected Gaming Mode boot mounted, read from PCR 11 (D-115, D-121, E-240).

D-115's initrd module measures one word into PCR 11 after ostree-prepare-root has mounted the deployment, between
systemd's `enter-initrd` and `leave-initrd` (image/files/usr/lib/dracut/modules.d/99tgos-pin; its prototype ran in a lab
VM, E-231, VIRTUAL):

  tgos-deployment:composefs-verity:cfs-sha256:<hex>  composefs mounted with fs-verity required (overlayfs verity=require)
  tgos-deployment:composefs:cfs-sha256:<hex>         composefs mounted, the files behind it unchecked
  tgos-deployment:unpinned:<reason>                  anything else; rawio and rawio-holder: a process kept
                                                     CAP_SYS_RAWIO, so the IOMMU domain type lock is missing (D-129);
                                                     init: the system's init did not open in the initrd (E-262, RC-2)

<hex> is the SHA-256 of the deployment's .ostree.cfs. Verity mode makes overlayfs check every file against that image's
digests when the file is opened, and nothing checks the image itself: the measurement is what pins it.

The rule (judge()): the records of systemd's log (eventlog.systemd_log) replay to the TPM's PCR 11 (the shortest prefix
that does counts; the log only grows), every counted record is a plain word (its SHA-256 is the digest that was
extended), and the words are exactly `enter-initrd`, one TGOS word, `leave-initrd`, then `sysinit` and `ready` or a
prefix of them. Since E-377 the initrd measures its posture word (`tgos-posture:...`, posture.py, K-13) right after
`enter-initrd`, before the TGOS word, and since E-650 the settings word (`tgos-settings:...`, settings.py, K-14) right after
the posture word; K-11 takes the sequence with or without them. Root can extend PCR 11 after the boot, but only after `leave-initrd`; the emergency units of D-115 cap
PCR 11 with `tgos-emergency`, and a second `enter-initrd` follows an emergency shell. The TGOS word must say
composefs-verity, and its digest must be one a release published in data/reference/deployments.json. A withdrawal in
any list wins, as in boot-files.json (bootfiles.py).

The order proves something only if the initrd measured from the start of the boot. Otherwise PCR 11 is still zero when
root gets control, and root could extend the whole sequence itself. So K-11 (checks.deployment_check) also needs K-10
to match an initrd that a lab run showed to measure the deployment and to stop a protected boot when it cannot
(boot-files.json `pins_deployment`; no published initrd has it yet, review RV40-1), K-6 to pass (a masked pcrphase unit
switches measuring off, RV40-2), and the word `tgos.mode=protected` in systemd's own reading of the measured command
line: the barriers and TGOS's measurement run under ConditionKernelCommandLine=tgos.mode=protected with
SYSTEMD_FORCE_MEASURE=1, and systemd's measured-OS mode (`systemd.tpm2_measured_os`) stays off, because with it systemd
also makes keys persistent in the TPM (review B1; checks.systemd_reads_protected).
The word is the initrd's own report of what it mounted; nothing after the boot checks that the running root is still
that deployment.

A release cannot list its own deployment's digest: the list is one of the files the digest covers. So the list of the
booted deployment never names it, and `tgos status` cannot judge it (UNKNOWN); a verifier with a later list can. K-11
is shown and not counted (D-121), until it has run on a real PC.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from tgos.eventlog.systemd_log import Pcr11Log
from tgos.evidence import strict_json_loads
from tgos.policy.bootfiles import first_only, is_there, misplaced_withdrawal, pinned_or, withdrawal_keys

FORMAT = "tgos-deployments/1"
DEFAULT_LIST = Path(__file__).resolve().parents[3] / "data" / "reference" / "deployments.json"
DEPLOYMENT_LIST = "usr/lib/tgos/data/reference/deployments.json"
MAX_ENTRIES = 1000
_TEXT_LIMIT = 300
_HEX64 = re.compile(r"[0-9a-f]{64}")
WORD = re.compile(r"tgos-deployment:(composefs-verity|composefs):cfs-sha256:([0-9a-f]{64})")
UNPINNED = re.compile(r"tgos-deployment:unpinned:([a-z0-9-]{1,40})")
ENTER, LEAVE = "enter-initrd", "leave-initrd"
AFTER = ("sysinit", "ready")
EMERGENCY = "tgos-emergency"
POSTURE_PREFIX = "tgos-posture:"                 # posture.PREFIX (E-377)
SETTINGS_PREFIX = "tgos-settings:"               # settings.PREFIX (E-650)
ZERO = bytes(32)
SHOWN = 60                       # characters of a word a result shows


@dataclass(frozen=True)
class Deployment:
    image: str
    cfs_sha256: str
    releases: tuple[str, ...] = ()
    withdrawn: str = ""

    @property
    def label(self) -> str:
        return f"{self.image} ({', '.join(self.releases) or 'no release named'})"


def _entry(raw: object) -> Deployment:
    if not isinstance(raw, dict):
        raise ValueError("an entry is not an object")
    image, digest, withdrawn = raw.get("image"), raw.get("cfs_sha256"), raw.get("withdrawn", "")
    if not isinstance(image, str) or not 0 < len(image) <= _TEXT_LIMIT:
        raise ValueError("'image' is missing or not a short string")
    if not isinstance(digest, str) or not _HEX64.fullmatch(digest):
        raise ValueError("'cfs_sha256' is not 64 lower-case hex digits")
    if not isinstance(withdrawn, str) or len(withdrawn) > _TEXT_LIMIT:
        raise ValueError("'withdrawn' is not a short string")
    releases = raw.get("releases", [])
    if not isinstance(releases, list) or not all(isinstance(r, str) and 0 < len(r) <= 64 for r in releases):
        raise ValueError("'releases' must be a list of short strings")
    misplaced = misplaced_withdrawal(raw)
    if misplaced:
        raise ValueError(f"the key {misplaced[0]!r:.40} is not one of this format there; 'withdrawn' belongs into the entry itself")
    return Deployment(image, digest, tuple(releases), withdrawn)


@dataclass
class DeploymentList:
    entries: list[Deployment] = field(default_factory=list)
    source: str = ""             # a path: for this process only, never in a result
    skipped: list[str] = field(default_factory=list)
    label: str = ""              # what a result may show: file name, entries, SHA-256 of the file

    def __post_init__(self) -> None:
        if not self.label:
            self.label = f"{self.source or 'no list'} ({len(self.entries)} entries)"

    @classmethod
    def load(cls, path: Path | str) -> "DeploymentList":
        """A file that cannot be read or is not this format gives an empty list (fail closed); a bad entry is skipped."""
        path = Path(path)
        try:
            blob = path.read_bytes()
            data = strict_json_loads(blob.decode("utf-8"))
        except FileNotFoundError:
            if is_there(path):
                return cls([], f"{path} (unreadable)", [f"{path.name}: a link to nothing"], f"{path.name} (unreadable)")
            return cls([], f"{path} (missing)", [], f"{path.name} (missing)")
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            return cls([], f"{path} (unreadable)", [f"{path.name}: {type(exc).__name__}"], f"{path.name} (unreadable)")
        if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("entries"), list):
            return cls([], f"{path} (unreadable)", [f"{path.name}: not a {FORMAT} file"], f"{path.name} (unreadable)")
        out, skipped = [], []
        for i, raw in enumerate(data["entries"][:MAX_ENTRIES]):
            try:
                out.append(_entry(raw))
            except ValueError as exc:
                skipped.append(f"{path.name} entry {i}: {exc}")
        if len(data["entries"]) > MAX_ENTRIES:
            skipped.append(f"{path.name}: entries after the first {MAX_ENTRIES} ignored")
        if withdrawal_keys({k: v for k, v in data.items() if k != "entries"}):
            skipped.append(f"{path.name}: a withdrawal outside the entries")
        label = f"{path.name} ({len(out)} entries, SHA-256 {hashlib.sha256(blob).hexdigest()[:16]}...)"
        return cls(out, str(path), skipped, label)

    @classmethod
    def union(cls, lists: list["DeploymentList"]) -> "DeploymentList":
        seen, out, skipped = set(), [], first_only(*(lst.skipped for lst in lists))
        for lst in lists:
            for e in lst.entries:
                if e not in seen:
                    seen.add(e)
                    out.append(e)
        label = lists[0].label if len(lists) == 1 else (
            f"{lists[0].label} + {len(lists) - 1} installed deployment list(s) ({len(out)} entries in all)")
        return cls(out, " + ".join(lst.source for lst in lists), skipped, label)


def deployments_for(wk) -> DeploymentList:
    """The list that travels with a WellKnownKeys `wk`, found as bootfiles.boot_files_for() finds boot-files.json: an
    explicit `wk.deployments`, else deployments.json next to the shim allowlist `wk` was loaded with, else the default
    copy, and with the default copy on a booted ostree system every installed deployment's list too."""
    from .bootfiles import local_boot_files_sources
    explicit = getattr(wk, "deployments", None)
    if isinstance(explicit, DeploymentList):
        return explicit
    base = pinned_or(wk, "deployments.json", DEFAULT_LIST)
    primary = DeploymentList.load(base)
    try:
        is_default = Path(base).resolve() == DEFAULT_LIST.resolve()
    except OSError:
        is_default = False
    extras = []
    if is_default:
        for p in local_boot_files_sources():             # .../usr/lib/tgos/data/reference/boot-files.json
            q = p.parent / "deployments.json"
            if is_there(q):
                extras.append(q)
    if extras and not is_there(base):                    # as boot_files_for()
        primary.skipped.append(f"{base.name}: missing")
    return DeploymentList.union([primary] + [DeploymentList.load(p) for p in extras]) if extras else primary


def shown(word: str | None) -> str:
    """A word as a result may show it: printable ASCII, at most SHOWN characters."""
    if word is None:
        return "(no word)"
    text = "".join(c if " " <= c <= "~" else "?" for c in word[:SHOWN])
    return text + ("..." if len(word) > SHOWN else "")


def _extend(value: bytes, digest_hex: str) -> bytes:
    return hashlib.sha256(value + bytes.fromhex(digest_hex)).digest()


@dataclass
class DeploymentFinding:
    ok: bool = False
    problems: list[str] = field(default_factory=list)
    words: list[str] = field(default_factory=list)       # the bound records' words, as shown()
    mode: str | None = None                              # composefs-verity | composefs | unpinned
    cfs_sha256: str | None = None
    entry: Deployment | None = None
    unlisted: bool = False                               # the one problem: no list names the digest
    list_unreadable: bool = False                        # the one problem: a list has a part that cannot be read, about this deployment perhaps (D-466)
    sequence_ok: bool = False                            # the words stand in the initrd's order (E-377: K-13 needs it)
    posture: str | None = None                           # the initrd's posture word, where the order holds (K-13)
    settings: str | None = None                          # the initrd's settings word, where the order holds (K-14)
    unpinned_reason: str | None = None


def judge(pcr11: bytes, log: Pcr11Log, reference: DeploymentList) -> DeploymentFinding:
    """K-11's rule for a TPM-bound PCR 11 value and the log read after it (module docstring)."""
    f = DeploymentFinding()
    if log.error is not None:
        f.problems.append(f"systemd's measurement log is {log.error}")
        return f
    bound: int | None = 0 if pcr11 == ZERO else None
    value = ZERO
    for i, r in enumerate(log.records if bound is None else ()):
        if r.sha256 is None:
            break
        value = _extend(value, r.sha256)
        if value == pcr11:
            bound = i + 1
            break
    if bound is None:
        f.problems.append(f"the {len(log.records)} PCR 11 record(s) of systemd's log do not replay to the TPM's PCR 11"
                          + (" (the log is marked incomplete: a record was lost)" if log.incomplete else "")
                          + (" (the agent cut the log)" if log.truncated else ""))
        return f
    records = log.records[:bound]
    f.words = [shown(r.string) for r in records]
    if bound == 0:
        f.problems.append("PCR 11 is empty: nothing was measured into it on this boot")
        return f
    for i, r in enumerate(records):
        try:
            plain = r.string is not None and hashlib.sha256(r.string.encode("utf-8")).hexdigest() == r.sha256
        except UnicodeEncodeError:       # a lone surrogate: strict_json_loads keeps them out, this is the backstop (RV40-5)
            plain = False
        if not plain:
            f.problems.append(f"PCR 11 record {i + 1} is not a plain word (its digest is not the SHA-256 of its text)")
            return f
    words = [r.string for r in records]
    if EMERGENCY in words:
        f.problems.append("the initrd's emergency or rescue shell ran on this boot (PCR 11 holds tgos-emergency)")
        return f
    if words[0] != ENTER:
        f.problems.append(f"PCR 11 does not begin with {ENTER} but with '{shown(words[0])}'")
        return f
    posture = settings = None
    if len(words) > 1 and words[1].startswith(POSTURE_PREFIX):     # E-377: the posture word, only in this place
        posture, words = words[1], [words[0]] + words[2:]
        if len(words) > 1 and words[1].startswith(SETTINGS_PREFIX):          # E-650: the settings word, only after it
            settings, words = words[1], [words[0]] + words[2:]
    if len(words) < 3 or words[2] != LEAVE:
        if posture is not None and (len(words) < 2 or not words[1].startswith("tgos-deployment:")):
            f.problems.append(f"no TGOS deployment measurement follows the {'settings' if settings else 'posture'} word")
        elif len(words) > 1 and not words[1].startswith("tgos-deployment:"):
            f.problems.append(f"no TGOS deployment measurement follows {ENTER} (an initrd without TGOS's module)")
        else:
            f.problems.append(f"PCR 11 does not hold {ENTER}, one TGOS word and {LEAVE} in this order")
        return f
    rest = words[3:]
    if tuple(rest) != AFTER[:len(rest)]:
        f.problems.append(f"after {LEAVE} PCR 11 holds {', '.join(shown(w) for w in rest)}, not {', '.join(AFTER)}: "
                          "something was measured into PCR 11 after the initrd")
        return f
    word = words[1]
    m, u = WORD.fullmatch(word), UNPINNED.fullmatch(word)
    if m or u:
        f.sequence_ok, f.posture, f.settings = True, posture, settings
    if u:
        f.mode, f.unpinned_reason = "unpinned", u.group(1)
        f.problems.append(f"the initrd measured the deployment as unpinned ({u.group(1)})")
        return f
    if not m:
        f.problems.append(f"'{shown(word)}' between {ENTER} and {LEAVE} is not a TGOS deployment measurement")
        return f
    f.mode, f.cfs_sha256 = m.group(1), m.group(2)
    if f.mode != "composefs-verity":
        f.problems.append("the deployment is mounted as composefs without fs-verity, so its files are not checked when "
                          "they are read")
        return f
    named = [e for e in reference.entries if e.cfs_sha256 == f.cfs_sha256]
    withdrawn = [e for e in named if e.withdrawn]
    if withdrawn:
        f.problems.append(f"the deployment {f.cfs_sha256[:16]}... is withdrawn: {withdrawn[0].withdrawn}")
        return f
    if named and reference.skipped:             # D-466, as K-12 does: a part that cannot be read may hold a withdrawal
        f.list_unreadable = True
        f.problems.append(f"the lists of deployments hold {len(reference.skipped)} part(s) that cannot be read "
                          f"({'; '.join(reference.skipped[:2])}), which may withdraw this deployment")
        return f
    if not named:
        f.unlisted, f.list_unreadable = True, bool(reference.skipped)
        f.problems.append(f"no published list names the deployment {f.cfs_sha256[:16]}... ({reference.label})" + (
            f", and the lists hold {len(reference.skipped)} part(s) that cannot be read ({'; '.join(reference.skipped[:2])})" if reference.skipped else ""))
        return f
    f.ok, f.entry = True, named[0]
    return f


# --- the system's init, as the initrd checks it (E-262 review RC-2, KI-152) -----------------------------------------------
SYSTEM_INIT = "usr/lib/systemd/systemd"        # systemd's SYSTEMD_BINARY_PATH, which it runs first after the switch
INIT_NAMES = (SYSTEM_INIT, "sbin/init")       # then /sbin/init; tgos-measure-deployment opens both under /sysroot
_LINK_LIMIT = 16


def resolve_in_root(root: Path, path: str) -> str:
    """`path` (relative to `root`) with every symbolic link on the way resolved inside `root`, as the kernel resolves it once
    `root` is `/`. An absolute link, a `..` above `root` or more than 16 links is a ValueError: tgos-measure-deployment opens
    the init as `/sysroot/...` in the initrd, where an absolute link would lead into the initrd's own root instead."""
    todo = [c for c in path.split("/") if c]
    done: list[str] = []
    hops = 0
    while todo:
        c = todo.pop(0)
        if c == ".":
            continue
        if c == "..":
            if not done:
                raise ValueError(f"{path}: a '..' leads above the image's root")
            done.pop()
            continue
        here = root.joinpath(*done, c)
        if here.is_symlink():
            hops += 1
            if hops > _LINK_LIMIT:
                raise ValueError(f"{path}: more than {_LINK_LIMIT} symbolic links")
            target = str(here.readlink())
            if target.startswith("/"):
                raise ValueError(f"/{'/'.join(done + [c])} is an absolute link ({target[:100]}); in the initrd it would lead "
                                 "into the initrd's own root")
            todo = [x for x in target.split("/") if x] + todo
            continue
        done.append(c)
    return "/".join(done)


def init_link_problems(root: Path) -> list[str]:
    """Why tgos-measure-deployment's check of the system's init (KI-152) would not see the file that systemd runs after the
    switch, for the image at `root` (empty: both names lead, by relative links only, to the regular file usr/lib/systemd/systemd).
    The image build stops on any (image/build/build.sh section 8b)."""
    problems = []
    for name in INIT_NAMES:
        try:
            got = resolve_in_root(root, name)
        except (ValueError, OSError) as exc:
            problems.append(f"/{name}: {exc}")
            continue
        if got != SYSTEM_INIT:
            problems.append(f"/{name} leads to /{got}, not /{SYSTEM_INIT}")
        elif not (root / got).is_file():
            problems.append(f"/{got} is not a regular file in the image")
    return problems
