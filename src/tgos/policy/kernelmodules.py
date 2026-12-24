"""K-12: whether the kernel modules a TGOS Protected Gaming Mode start measured are a release's own (D-133, E-374).

The kernel's IMA arch policy under Secure Boot measures every module file read for loading (finit_module, MODULE_CHECK)
into PCR 10, as the SHA-256 of the file; a compressed module is recorded with the compressed file's digest. A module
loaded from memory (init_module) is recorded only as critical data, `modules`/`init_module`, whose buffer field holds the
SHA-256 of the module the kernel received; that happens only when a critical-data rule exists (`ima_policy=critical_data`
on the command line), which also makes ima_init record the kernel's version right after boot_aggregate. Sources:
evidence/ima-modules/sources.md (Linux v7.3), research/ima-module-attestation.md.

The rule (judge()), over the entries the TPM's PCR 10 binds (the verifier and the local collector pass them only with
an `ok` boot_aggregate seal):
- an entry is judged by its template and digest, never by its name: a name can be a bare file name (ima_d_path falls
  back to the dentry name) and an entry of another kind can carry any name;
- a file entry (no buffer field) must be the SHA-256 of a module file listed for the kernel K-10 matched;
- a module that a release withdrew afterwards (`withdrawn_modules`: the SHA-256 of its file and of its contents, with a
  reason, for a known flaw: TGOS-REV-1, D-134) is named as withdrawn, with the reason, in any list and whatever path a list
  gives it, and fails the check like an unknown module: firm only before anything opens the result;
- a buffer entry named `init_module` must hold the SHA-256 of a listed module as the kernel received it (the
  decompressed module for a compressed file), and its digest field must be the SHA-256 of that buffer;
- `kernel_version` must be entry 1 (where ima_init writes it) and name the kernel K-10 matched;
- `ima_policy_loaded`, `ima_policy_written`, a kexec record, a violation, a digest that is not SHA-256 or an entry in
  another PCR leave the result open: a new policy or kernel decides what is measured after it, and the others cannot be
  compared.

An entry means a module was read for loading, not that the kernel took it: a module the kernel refused is recorded too.
Built-in drivers are not modules and are not in any list. A module loaded before IMA starts (late initcall) is not
recorded [UNTESTED whether it happens on TGOS]. Root can extend PCR 10 itself, so entries can be added after the
kernel's own; it cannot remove one. K-12 is shown and not counted in the verdict (D-133).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from tgos.evidence import strict_json_loads
from tgos.policy.bootfiles import first_only, is_there, pinned_or, withdrawal_keys

FORMAT = "tgos-kernel-modules/1"
DEFAULT_LIST = Path(__file__).resolve().parents[3] / "data" / "reference" / "kernel-modules.json"
DEPLOYMENT_LIST = "usr/lib/tgos/data/reference/kernel-modules.json"
MAX_KERNELS = 100
MAX_MODULES = 50_000             # per kernel; a 7.3.6 TGOS image has 5,140
MAX_SHOWN = 20                   # unknown entries a result lists
_TEXT_LIMIT = 300
_PATH_LIMIT = 512
_HEX64 = re.compile(r"[0-9a-f]{64}")
_KVER = re.compile(r"[0-9A-Za-z._+~-]{1,128}")
IMA_PCR = 10
INIT_MODULE, KERNEL_VERSION, POLICY_LOADED = "init_module", "kernel_version", "ima_policy_loaded"
# Linux v7.3 also records a policy written to IMA, before it is parsed (ima_main.c ima_measure_raw_policy, a POLICY_CHECK
# rule), and the load and start of a kexec (ima_kexec.c ima_measure_kexec_event, critical data): after either, what the list
# holds may be another policy's or another kernel's choice (E-375).
POLICY_WRITTEN, KEXEC_EVENTS = "ima_policy_written", ("kexec_load", "kexec_execute")
SHOWN = 80                       # characters of an entry's name a result shows


def shown(name: str, limit: int = SHOWN) -> str:
    """A name as a result may show it: printable ASCII, at most `limit` characters."""
    text = "".join(c if " " <= c <= "~" else "?" for c in name[:limit])
    return text + ("..." if len(name) > limit else "")


@dataclass(frozen=True)
class KernelModules:
    """The modules TGOS releases published for one kernel build: digest -> path under usr/lib/modules/<kernel>/."""
    kernel_version: str
    files: dict[str, str]                 # SHA-256 of a module file -> its path
    unpacked: dict[str, str]              # SHA-256 of a compressed module's contents -> its path
    images: tuple[str, ...] = ()
    releases: tuple[str, ...] = ()
    withdrawn: str = ""
    # SHA-256 of a withdrawn module's file or contents -> why TGOS withdrew it (TGOS-REV-1, D-134): a module of a release
    # with a known flaw. By digest, not by path: a fixed build of the module at the same path is not withdrawn (review
    # RW76-1), and no list can take a withdrawal back by naming the same bytes under another path (RW76-2).
    withdrawn_modules: dict[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return (f"{self.kernel_version} ({', '.join(self.images) or 'no image named'}; "
                f"{', '.join(self.releases) or 'no release named'}; {len(self.files)} module files)")

    def received(self, digest: str) -> str | None:
        """Path of the module whose contents, as init_module receives them, have this SHA-256."""
        return self.unpacked.get(digest) or self.files.get(digest)

    def withdrawal(self, digest: str) -> str | None:
        """Why the module file or contents with this SHA-256 was withdrawn, or None if it was not."""
        return self.withdrawn_modules.get(digest)

    def path_of(self, digest: str) -> str:
        """The path a list gives to this digest, for showing only."""
        return self.files.get(digest) or self.unpacked.get(digest) or "(a digest no list names)"


def _digests(raw: object, what: str) -> dict[str, str]:
    if not isinstance(raw, dict) or len(raw) > MAX_MODULES:
        raise ValueError(f"'{what}' is not an object of at most {MAX_MODULES} entries")
    for digest, path in raw.items():
        if not _HEX64.fullmatch(digest):
            raise ValueError(f"'{what}' has a key that is not 64 lower-case hex digits")
        if not isinstance(path, str) or not 0 < len(path) <= _PATH_LIMIT:
            raise ValueError(f"'{what}' has a path that is not a short string")
    return dict(raw)


def _withdrawn_modules(raw: object) -> dict[str, str]:
    """'withdrawn_modules': SHA-256 of a module file or of its contents -> a reason that is not empty. The digests are not
    checked against the entry's modules here (another list for the same kernel may list the module); tools/kernelmodules.py
    verify does that for TGOS's list."""
    if not isinstance(raw, dict) or len(raw) > 2 * MAX_MODULES:
        raise ValueError(f"'withdrawn_modules' is not an object of at most {2 * MAX_MODULES} entries")
    for digest, why in raw.items():
        if not _HEX64.fullmatch(digest):
            raise ValueError("'withdrawn_modules' has a key that is not 64 lower-case hex digits")
        if not isinstance(why, str) or not why.strip() or len(why) > _TEXT_LIMIT:
            raise ValueError("'withdrawn_modules' has a reason that is empty or not a short string")
    return dict(raw)


# Every key an entry may have. An unknown one (a misspelled "withdrawn_module", say) makes the entry unreadable, so K-12
# judges nothing rather than miss a withdrawal it cannot read (review RW76-6).
ENTRY_KEYS = frozenset(("kernel_version", "images", "releases", "sources", "withdrawn", "withdrawn_modules", "modules",
                        "unpacked"))


def _short_strings(raw: object, what: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(r, str) and 0 < len(r) <= _TEXT_LIMIT for r in raw):
        raise ValueError(f"'{what}' must be a list of short strings")
    return tuple(raw)


def _kernel(raw: object) -> KernelModules:
    if not isinstance(raw, dict):
        raise ValueError("an entry is not an object")
    unknown = sorted(str(k)[:40] for k in raw if k not in ENTRY_KEYS)
    if unknown:
        raise ValueError(f"unknown key(s) {', '.join(map(repr, unknown[:3]))}")
    kver, withdrawn = raw.get("kernel_version"), raw.get("withdrawn", "")
    if not isinstance(kver, str) or not _KVER.fullmatch(kver):
        raise ValueError("'kernel_version' is missing or not a kernel release")
    if not isinstance(withdrawn, str) or len(withdrawn) > _TEXT_LIMIT:
        raise ValueError("'withdrawn' is not a short string")
    return KernelModules(kver, _digests(raw.get("modules"), "modules"), _digests(raw.get("unpacked", {}), "unpacked"),
                         _short_strings(raw.get("images", []), "images"),
                         _short_strings(raw.get("releases", []), "releases"), withdrawn,
                         _withdrawn_modules(raw.get("withdrawn_modules", {})))


@dataclass
class KernelModulesList:
    kernels: list[KernelModules] = field(default_factory=list)
    source: str = ""             # a path: for this process only, never in a result
    skipped: list[str] = field(default_factory=list)
    label: str = ""              # what a result may show: file name, kernels, SHA-256 of the file

    def __post_init__(self) -> None:
        if not self.label:
            self.label = f"{self.source or 'no list'} ({len(self.kernels)} kernels)"

    @classmethod
    def load(cls, path: Path | str) -> "KernelModulesList":
        """A file that cannot be read or is not this format gives an empty list (fail closed); a bad entry is skipped."""
        path = Path(path)
        try:
            blob = path.read_bytes()
            data = strict_json_loads(blob.decode("utf-8"))
        except FileNotFoundError:
            if is_there(path):
                return cls([], f"{path} (unreadable)", [f"{path.name}: a link to nothing"], f"{path.name} (unreadable)")
            return cls([], f"{path} (missing)", [], f"{path.name} (missing)")
        except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
            return cls([], f"{path} (unreadable)", [f"{path.name}: {type(exc).__name__}"], f"{path.name} (unreadable)")
        if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("kernels"), list):
            return cls([], f"{path} (unreadable)", [f"{path.name}: not a {FORMAT} file"], f"{path.name} (unreadable)")
        out, skipped = [], []
        for i, raw in enumerate(data["kernels"][:MAX_KERNELS]):
            try:
                out.append(_kernel(raw))
            except ValueError as exc:
                skipped.append(f"{path.name} kernel {i}: {exc}")
        if len(data["kernels"]) > MAX_KERNELS:
            skipped.append(f"{path.name}: kernels after the first {MAX_KERNELS} ignored")
        if withdrawal_keys({k: v for k, v in data.items() if k != "kernels"}):
            skipped.append(f"{path.name}: a withdrawal outside the kernels")
        label = f"{path.name} ({len(out)} kernels, SHA-256 {hashlib.sha256(blob).hexdigest()[:16]}...)"
        return cls(out, str(path), skipped, label)

    @classmethod
    def union(cls, lists: list["KernelModulesList"]) -> "KernelModulesList":
        out, skipped = [], first_only(*(lst.skipped for lst in lists))
        for lst in lists:
            out += lst.kernels
        label = lists[0].label if len(lists) == 1 else (
            f"{lists[0].label} + {len(lists) - 1} installed kernel-module list(s)")
        return cls(out, " + ".join(lst.source for lst in lists), skipped, label)

    def for_kernel(self, kernel_version: str) -> tuple[KernelModules | None, str]:
        """The union of every entry for `kernel_version`, and the reason of a withdrawal ("" if none). A withdrawal in
        any list wins, as in boot-files.json, and so does a module's withdrawal (D-134): a list that still names the
        module without it cannot take it back."""
        found = [k for k in self.kernels if k.kernel_version == kernel_version]
        if not found:
            return None, ""
        withdrawn = next((k.withdrawn for k in found if k.withdrawn), "")
        files, unpacked, pulled = {}, {}, {}
        for k in found:
            files.update(k.files)
            unpacked.update(k.unpacked)
            for digest, why in k.withdrawn_modules.items():
                pulled.setdefault(digest, why)
        images = tuple(dict.fromkeys(i for k in found for i in k.images))
        releases = tuple(dict.fromkeys(r for k in found for r in k.releases))
        return KernelModules(kernel_version, files, unpacked, images, releases, withdrawn, pulled), withdrawn


def kernel_modules_for(wk) -> KernelModulesList:
    """The list that travels with a WellKnownKeys `wk`, found as bootfiles.boot_files_for() finds boot-files.json: an
    explicit `wk.kernel_modules`, else kernel-modules.json next to the shim allowlist `wk` was loaded with, else the
    default copy, and with the default copy on a booted ostree system every installed deployment's list too (a rollback
    boots an older release, whose list names its own kernel)."""
    from .bootfiles import local_boot_files_sources
    explicit = getattr(wk, "kernel_modules", None)
    if isinstance(explicit, KernelModulesList):
        return explicit
    base = pinned_or(wk, "kernel-modules.json", DEFAULT_LIST)
    primary = KernelModulesList.load(base)
    try:
        is_default = Path(base).resolve() == DEFAULT_LIST.resolve()
    except OSError:
        is_default = False
    extras = []
    if is_default:
        for p in local_boot_files_sources():             # .../usr/lib/tgos/data/reference/boot-files.json
            q = p.parent / "kernel-modules.json"
            if is_there(q):
                extras.append(q)
    if extras and not is_there(base):                    # as boot_files_for()
        primary.skipped.append(f"{base.name}: missing")
    return KernelModulesList.union([primary] + [KernelModulesList.load(p) for p in extras]) if extras else primary


@dataclass
class ModuleFinding:
    """What judge() found in the bound entries after boot_aggregate. Every list is capped at MAX_SHOWN items: root can
    extend PCR 10 itself, so the bound part can hold hundreds of thousands of entries of its making (review RK12-2)."""
    judged: int = 0                                            # bound entries after boot_aggregate
    files_known: int = 0
    buffers_known: int = 0
    unknown: list[dict] = field(default_factory=list)          # {"index", "kind", "name", "sha256"}
    unknown_count: int = 0
    unknown_firm: int = 0                                      # unknown entries before anything left the result open
    critical_data: bool = False                                # entry 1 is the kernel's own kernel_version record
    kernel_version_seen: list[str] = field(default_factory=list)
    other_buffers: list[str] = field(default_factory=list)     # names of other buffer measurements
    open: list[str] = field(default_factory=list)              # what leaves the result open (UNKNOWN)
    open_count: int = 0
    wrong: list[str] = field(default_factory=list)             # what makes it fail, besides unknown modules
    withdrawn: list[dict] = field(default_factory=list)        # {"index", "kind", "module", "sha256", "reason"} (D-134)
    withdrawn_count: int = 0
    withdrawn_firm: int = 0                                    # withdrawn modules before anything left the result open

    def add_unknown(self, index: int, kind: str, name: str, digest: str) -> None:
        self.unknown_count += 1
        if not self.open_count:
            self.unknown_firm += 1
        if len(self.unknown) < MAX_SHOWN:
            # the file name only: a path can hold a user's name (a module built in a home directory, review RK12-7)
            self.unknown.append({"index": index, "kind": kind, "name": shown(name.rsplit("/", 1)[-1]),
                                 "sha256": digest})

    def add_withdrawn(self, index: int, kind: str, path: str, digest: str, reason: str) -> None:
        """A module that TGOS withdrew (TGOS-REV-1, D-134). Firm only before the first opener, as an unknown entry: after it
        a file entry need not be a module read for loading. The firm ones therefore come first in `withdrawn`."""
        self.withdrawn_count += 1
        if not self.open_count:
            self.withdrawn_firm += 1
        if len(self.withdrawn) < MAX_SHOWN:
            # the reason whole, as the tool takes it (review RW76-5); the path up to the list's limit for a path
            self.withdrawn.append({"index": index, "kind": kind, "module": shown(path, _PATH_LIMIT), "sha256": digest,
                                   "reason": shown(reason, _TEXT_LIMIT)})

    def add_open(self, why: str) -> None:
        self.open_count += 1
        if len(self.open) < MAX_SHOWN:
            self.open.append(why)


# Kernel parameters that change what IMA measures or how it writes the list (security/integrity/ima, Linux v7.3).
# ima_policy= takes "|"-separated built-in policies and adds up over its occurrences: tcb puts dont_measure rules (proc,
# sysfs, configfs, efivarfs ...) before the arch policy's module rule, so a module read from such a file system leaves no
# entry. ima_appraise and ima_appraise_tcb change appraisal, not measurement; ima_canonical_fmt is the native order on x86.
# The kernel matches a __setup() name as a prefix of the word (init/main.c obsolete_checksetup()): "ima_tcb" has no "=",
# so ima_tcbx or ima_tcb=0 select the tcb policy too (review RK12-6); the others end in "=" and match only their name.
IMA_WORDS = ("ima_policy", "ima_template", "ima_template_fmt", "ima_hash", "ima")
IMA_PREFIX_WORDS = ("ima_tcb",)


def ima_words(cmd) -> list[str]:
    """The words of the measured command line that may change what IMA recorded: every IMA_WORDS parameter and every
    word that starts with an IMA_PREFIX_WORDS name, except ima_policy=critical_data (which only adds the critical-data
    rule). Shown as the line spells them, at most MAX_SHOWN."""
    out = []
    for name, value, word in cmd.tokens:
        if name not in IMA_WORDS and not name.startswith(IMA_PREFIX_WORDS):
            continue
        if name == "ima_policy" and value is not None and all(
                t == "critical_data" for t in value.replace(" ", "|").split("|")):
            continue
        if len(out) < MAX_SHOWN:
            out.append(shown(word))
    return out


def _buffer(entry) -> bytes | None:
    """The buffer field of a buffer measurement; None for a file measurement (no buf field, or an empty one)."""
    from ..eventlog import ima as imamod
    ids = imamod.template_fields(entry.template) or ()
    if "buf" not in ids:
        return None
    fields = entry.fields
    i = ids.index("buf")
    return fields[i] if i < len(fields) and fields[i] else None


def judge(entries: list, kernel: KernelModules) -> ModuleFinding:
    """Judge the TPM-bound IMA entries `entries` (entry 0 is boot_aggregate, which the seal checked) against the
    modules listed for the kernel that K-10 matched. An unknown entry counts as firm (unknown_firm) only before the first
    entry that leaves the result open: after a new policy, a violation or an entry in another PCR, IMA's rules may not
    be the kernel's own, and a file entry need not be a module (review RK12-1)."""
    from ..eventlog import ima as imamod
    f = ModuleFinding()
    for e in entries[1:]:
        f.judged += 1
        if e.pcr != IMA_PCR:
            f.add_open(f"entry {e.index} is in PCR {e.pcr}, which the IMA seal does not bind")
            continue
        if e.violation:
            f.add_open(f"entry {e.index} is a violation (IMA could not record what was read)")
            continue
        try:
            algo, digest = e.event_digest()
        except imamod.ImaLogError as exc:
            f.add_open(f"entry {e.index} has no readable digest ({exc})")
            continue
        buf = _buffer(e)
        if (imamod.template_fields(e.template) or ("",))[0] == "d-ngv2" and not e.fields[0].startswith(b"ima:"):
            f.add_open(f"entry {e.index} records an fs-verity digest, and the lists hold the SHA-256 of files")
            continue
        if algo != "sha256" or len(digest) != 32:
            f.add_open(f"entry {e.index} records a {shown(algo)} digest, and the lists hold SHA-256 digests")
            continue
        if buf is None:
            d = digest.hex()
            if kernel.withdrawal(d) is not None:          # withdrawn wins, also over a list that names the digest
                f.add_withdrawn(e.index, "file", kernel.path_of(d), d, kernel.withdrawal(d))
            elif kernel.files.get(d) is None:
                f.add_unknown(e.index, "file", e.name, d)
            else:
                f.files_known += 1
            continue
        name = e.name
        if hashlib.sha256(buf).digest() != digest:
            f.add_open(f"entry {e.index} ({shown(name)}): its digest is not the SHA-256 of its buffer, so the kernel did "
                       "not record it")
        elif name == INIT_MODULE:
            if len(buf) != 32:
                f.add_open(f"entry {e.index} (init_module) holds {len(buf)} bytes, not a SHA-256 digest")
            elif kernel.withdrawal(buf.hex()) is not None:
                f.add_withdrawn(e.index, "init_module", kernel.path_of(buf.hex()), buf.hex(), kernel.withdrawal(buf.hex()))
            elif kernel.received(buf.hex()) is None:
                f.add_unknown(e.index, "init_module", name, buf.hex())
            else:
                f.buffers_known += 1
        elif name == KERNEL_VERSION:
            text = buf.decode("utf-8", errors="replace")
            if len(f.kernel_version_seen) < MAX_SHOWN:
                f.kernel_version_seen.append(shown(text))
            if e.index == 1:
                if text == kernel.kernel_version:
                    f.critical_data = True
                else:
                    f.wrong.append(f"the kernel recorded its version as {shown(text)!r} (entry 1), and K-10 matched "
                                   f"{kernel.kernel_version}")
            else:
                f.add_open(f"entry {e.index} names the kernel's version where the kernel never writes it (it writes it "
                           "as entry 1)")
        elif name == POLICY_LOADED:
            f.add_open(f"a new IMA policy was loaded (entry {e.index}): what is measured after it is that policy's "
                       "choice")
        elif name == POLICY_WRITTEN:
            f.add_open(f"a policy was written to IMA (entry {e.index}): if the kernel took it, what is measured after it is "
                       "that policy's choice")
        elif name in KEXEC_EVENTS:
            f.add_open(f"entry {e.index} records a kexec ({name}): what follows it may be another kernel's")
        elif len(f.other_buffers) < MAX_SHOWN and shown(name) not in f.other_buffers:
            f.other_buffers.append(shown(name))
    return f
