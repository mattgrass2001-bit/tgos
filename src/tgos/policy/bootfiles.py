"""Reference values for the kernel and the initrd of each TGOS release (roadmap task 6, threat-model risk R10, D-106).

The TGOS build never touches the kernel or the initramfs: both come from the pinned Bazzite base, and image/build/build.sh
stops when the boot payload changes. So every image built on one base boots the same two files, and their digests can be
published per release in data/reference/boot-files.json (written by tools/bootfiles.py from a published image or an image
root). Each entry pairs one kernel with the initrd(s) of one image variant:

  vmlinuz_authenticode_sha256  what shim extends into PCR 4 when GRUB has it verify the kernel (the third PCR 4 boot
                               application of TGOS's path, measured.tgos_boot_path(); the same digest firmware would use)
  vmlinuz_sha256               what GRUB extends into PCR 9 when its `linux` command opens the kernel file
  initrd                       the SHA-256 of each file of GRUB's `initrd` command, in order (PCR 9)

K-10 (checks.py) judges a measured TGOS Protected Gaming Mode boot with boot_files_finding(). It reads only digests that
replay binds: PCR 4's kernel application and the sequence of PCR 9 extensions. PCR 9's labels and event types are not
covered by the digests, so they are never read. The rule: the PCR 4 kernel is a listed kernel that is not withdrawn; its
file digest occurs exactly once in PCR 9; directly after it come the initrd digests of an entry with that kernel; and PCR 9
holds nothing after them. GRUB's `initrd` command is the last thing it measures before it boots, so a second cpio after the
initrd (an initrd that overrides files), an exchanged initrd, the kernel read twice, or anything extended into PCR 9 after
boot fails. And after the kernel's command line GRUB ran exactly one command, its `initrd` command (PCR 8, digest-bound),
naming as many files as the entry has, all on the kernel image's device and none on a network, so the files cannot be read
by another command, or by an `initrd` command that then fails (review RB-5, KI-147, audit B4-2: initrd_command_problem()).
Two ways were found for GRUB to read files without a measured command: its graphical menu reads a theme file, and its
rescue mode runs commands unmeasured. So PCR 8 must not name 'gfxterm' or 'normal_exit' anywhere (audit B4-1, review
RA4-1, D-124: unmeasured_path_problem()). A PASS does not prove that the `initrd` command read the files: it shows that no
reader that GRUB measures did, and that the two unmeasured paths found in GRUB's source were not opened. Others may exist
(KI-149). Shown on genuine
lab boots (VIRTUAL): the vectors in tests/vectors/tgos-dev-* (the base of 0.1.6 and 0.1.7) and the 0.1.8 lab vector
(evidence/M5/0.1.8/handoff-8c/vectors-7.3.6) carry exactly the digests of the published images' files.

A withdrawal wins: a kernel that any entry of any list withdraws is refused, also where another list (an older deployment's)
still names it (review RB-2). A withdrawal that cannot be read refuses too (D-466): the entry's kernel, where the entry still
says which one it is, and otherwise every kernel, because it could be any of them. The default list is the installed (or repository) copy. On a booted ostree system every
installed deployment's list counts too, as the GRUB allowlist's extra entries do (FF3-1): after a rollback the booted
deployment is an older release. That applies to local appraisal and to a verifier that runs from the installed copy on a
TGOS PC; a verifier pinned to its own copy (a boot-files.json next to its shim allowlist, or an explicit `wk.bootfiles`)
reads only that. The attester's evidence never carries a list. A file that is missing or unreadable gives an empty list,
and K-10 then fails (fail closed); an installed deployment's list that is there and cannot be read refuses too. Results name a list by its file name, entry count and SHA-256, never by its path
(review RB-6: a verifier's path can hold an account name).
"""
from __future__ import annotations

import difflib
import hashlib
import lzma
import os
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import threading
import zlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from tgos.evidence import strict_json_loads
from tgos.policy import initramfs
from tgos.policy.authenticode import authenticode_digest
from tgos.policy.refusal import Refusal, parse_refusal

# Never change this name, and never give the file a new key with "withdr" in it: a PC that went back to an older version reads this
# file of the newer one too, and what the older one cannot read refuses its start (D-466). Another format needs another file name.
FORMAT = "tgos-boot-files/1"
DEFAULT_BOOT_FILES = Path(__file__).resolve().parents[3] / "data" / "reference" / "boot-files.json"
DEPLOYMENT_BOOT_FILES = "usr/lib/tgos/data/reference/boot-files.json"
OSTREE_BOOTED = Path("/run/ostree-booted")
OSTREE_DEPLOY_ROOT = Path("/ostree/deploy")
IMAGES = {"desktop": "tgos", "nvidia-open": "tgos-nvidia"}      # TGOS_VARIANT -> published image name
# D-572: the kernels of the bases that the next build stands on, for the build alone (load_base_kernels). It is another file with
# another format name on purpose: no judge reads it, and a PC that went back to an older version never meets a form it cannot read.
BASE_KERNELS_FORMAT = "tgos-base-kernels/1"
DEFAULT_BASE_KERNELS = DEFAULT_BOOT_FILES.with_name("base-kernels.json")
MAX_BASE_KERNELS = len(IMAGES)              # an edition has one pinned base, and a base one kernel
BASE_KERNELS_LIMIT = 1 << 20                # bytes; the file with a kernel for each edition has about 1,500
MAX_ENTRIES = 1000
MAX_INITRDS = 8
_HEX64 = re.compile(r"[0-9a-f]{64}")
_KVER = re.compile(r"[0-9A-Za-z._+~-]{1,128}")
_RELEASE = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}")
_TEXT_LIMIT = 300


@dataclass(frozen=True)
class BootFiles:
    """One published kernel and the initrd(s) an image variant boots with it."""
    image: str
    kernel_version: str
    vmlinuz_sha256: str
    vmlinuz_authenticode_sha256: str
    initrd_sha256: tuple[str, ...]
    releases: tuple[str, ...] = ()
    base: str = ""
    withdrawn: str = ""          # non-empty: no longer accepted, and why (the home of a BYOVK deny-list, R10)
    # K-11 (D-121): a lab run showed that this initrd measures the deployment it mounts into PCR 11 between enter-initrd
    # and leave-initrd, and that a protected boot stops when that measurement fails. Set by hand after that run, never
    # by tools/bootfiles.py; without it PCR 11 proves nothing about the deployment (an initrd that measures nothing
    # leaves PCR 11 to whoever gets root).
    pins_deployment: bool = False
    # D-331: the initrd holds TGOS's program that measures the PC's security state into PCR 11 (initramfs.records_state(), read from the
    # file by tools/bootfiles.py and the image build; no lab run needed). Not proof that it measured before anything else could run:
    # that is pins_deployment. Without it, a state in PCR 11 is not this initrd's.
    records_state: bool = False
    # D-331: an initrd that records nothing, whose PCs' own report of the IOMMU and the BPF LSM still counts until this day, because
    # they need time to update. An entry that has neither this nor records_state never gets a pass on the PC's word alone.
    report_refusal: Refusal | None = None

    @property
    def label(self) -> str:
        return f"{self.image} {self.kernel_version} ({', '.join(self.releases) or 'no release named'})"


def _entry(raw: object) -> BootFiles:
    """One entry of the file, checked; ValueError names what is wrong."""
    if not isinstance(raw, dict):
        raise ValueError("an entry is not an object")
    def text(key: str, pattern: re.Pattern | None = None, optional: bool = False) -> str:
        v = raw.get(key, "" if optional else None)
        if not isinstance(v, str) or (not optional and not v) or len(v) > _TEXT_LIMIT:
            raise ValueError(f"{key!r} is missing or not a short string")
        if pattern is not None and not pattern.fullmatch(v):
            raise ValueError(f"{key!r} is not of the expected form")
        return v
    initrd = raw.get("initrd")
    if not isinstance(initrd, list) or not 1 <= len(initrd) <= MAX_INITRDS:
        raise ValueError(f"'initrd' must list 1 to {MAX_INITRDS} files")
    digests = []
    for f in initrd:
        d = f.get("sha256") if isinstance(f, dict) else None
        if not isinstance(d, str) or not _HEX64.fullmatch(d):
            raise ValueError("an initrd file has no lower-case hex SHA-256")
        digests.append(d)
    releases = raw.get("releases", [])
    if not isinstance(releases, list) or not all(isinstance(r, str) and 0 < len(r) <= 64 for r in releases):
        raise ValueError("'releases' must be a list of short strings")
    pins = raw.get("pins_deployment", False)
    if not isinstance(pins, bool):
        raise ValueError("'pins_deployment' must be true or false")
    records = raw.get("records_state", False)
    if not isinstance(records, bool):
        raise ValueError("'records_state' must be true or false")
    misplaced = misplaced_withdrawal(raw)
    if misplaced:
        raise ValueError(f"the key {misplaced[0]!r:.40} is not one of this format there; 'withdrawn' belongs into the entry itself")
    if odd := refusal_keys({k: v for k, v in raw.items() if k != "report_refusal"}):
        raise ValueError(f"the key {odd[0]!r:.40} is not one of this format there; 'report_refusal' belongs into the entry itself")
    refusal = parse_refusal(raw.get("report_refusal"))
    if refusal is not None and (records or pins):
        raise ValueError("'report_refusal' is only for an initrd that records no state")
    return BootFiles(image=text("image"), kernel_version=text("kernel_version", _KVER),
                     vmlinuz_sha256=text("vmlinuz_sha256", _HEX64),
                     vmlinuz_authenticode_sha256=text("vmlinuz_authenticode_sha256", _HEX64),
                     initrd_sha256=tuple(digests), releases=tuple(releases), base=text("base", optional=True),
                     withdrawn=text("withdrawn", optional=True), pins_deployment=pins, records_state=records,
                     report_refusal=refusal)


def withdrawal_keys(raw: object, words: tuple[str, ...] = ("withdrawn", "revoked"), stems: tuple[str, ...] = ("withdr", "revok", "revoc")) -> list[str]:
    """Every key in `raw`, at any depth, that is one of `words` or looks like it. Only these: a list of a later version may have keys
    that this version does not know, and a PC that went back to this version reads it (see FORMAT)."""
    found, todo = [], [raw]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            for k, v in x.items():
                like = k.lower()
                parts = {like, *re.split("[^a-z]+", like)}                  # "withrawn_since" too
                if any(s in like for s in stems) or any(len(w) < 20 and difflib.get_close_matches(w, words, cutoff=0.8) for w in parts):
                    found.append(k)
                todo.append(v)
        elif isinstance(x, list):
            todo += x
    return found


def refusal_keys(raw: object) -> list[str]:
    """The same for a refusal from a day on (tgos.policy.refusal): misspelled, it would never come into force."""
    return withdrawal_keys(raw, ("refusal",), ("refus",))


def misplaced_withdrawal(entry: dict) -> list[str]:
    """The keys of an entry, and of the objects in it, that look like a withdrawal and stand where nobody reads them."""
    return withdrawal_keys({k: v for k, v in entry.items() if k != "withdrawn"})


def _may_withdraw(raw: object) -> bool:
    """Whether an entry that cannot be read may withdraw its kernel: it says anything but nothing under 'withdrawn', or it
    cannot be told."""
    return not isinstance(raw, dict) or raw.get("withdrawn", "") != "" or bool(misplaced_withdrawal(raw))


@dataclass
class BootFilesList:
    entries: list[BootFiles] = field(default_factory=list)
    source: str = ""             # where it came from (a path: for this process only, never in a result)
    skipped: list[str] = field(default_factory=list)
    label: str = ""              # what a result may show: file name, entries, SHA-256 of the file
    # D-466: a withdrawal that cannot be read still counts. For the kernel it names, by its PCR 4 Authenticode and by its file's SHA-256
    # -> which entry it is and what is wrong with it; and where no kernel can be told, for every one.
    refused: dict[str, str] = field(default_factory=dict)
    unusable: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.label:
            self.label = f"{self.source or 'no list'} ({len(self.entries)} entries)"

    def __len__(self) -> int:
        return len(self.entries)

    @classmethod
    def load(cls, path: Path | str) -> "BootFilesList":
        """The entries of one file. A file that cannot be read or is not this format gives an empty list (fail closed);
        a bad entry is skipped and named, the others count."""
        path = Path(path)
        try:
            blob = path.read_bytes()
            data = strict_json_loads(blob.decode("utf-8"))      # one value per key: of two 'withdrawn' the last would win
        except FileNotFoundError:
            if is_there(path):
                return cls._unreadable(path, "a link to nothing")
            return cls([], f"{path} (missing)", [], f"{path.name} (missing)")
        except (OSError, ValueError) as exc:
            return cls._unreadable(path, type(exc).__name__)
        if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("entries"), list):
            return cls._unreadable(path, f"not a {FORMAT} file")
        out, skipped, refused, unusable = [], [], {}, []
        for i, raw in enumerate(data["entries"][:MAX_ENTRIES]):
            try:
                out.append(_entry(raw))
            except ValueError as exc:
                why = f"{path.name} entry {i}: {exc}"
                skipped.append(why)
                if _may_withdraw(raw):
                    kernel = raw.get("vmlinuz_authenticode_sha256") if isinstance(raw, dict) else None
                    kernel = kernel.strip().lower() if isinstance(kernel, str) else ""
                    if _HEX64.fullmatch(kernel):
                        refused.setdefault(kernel, why)
                        file, version = raw.get("vmlinuz_sha256"), raw.get("kernel_version")
                        if isinstance(file, str) and _HEX64.fullmatch(file.strip().lower()):
                            refused.setdefault(file.strip().lower(), why)
                        if isinstance(version, str) and version.strip():                # with a digit wrong in the digests it still says which kernel is meant
                            refused.setdefault(version.strip(), why)
                    else:
                        unusable.append(why)
        if len(data["entries"]) > MAX_ENTRIES:
            unusable.append(f"{path.name}: more than {MAX_ENTRIES} entries")
            skipped.append(f"{path.name}: entries after the first {MAX_ENTRIES} ignored")
        if withdrawal_keys({k: v for k, v in data.items() if k != "entries"}):
            unusable.append(f"{path.name}: a withdrawal outside the entries")
            skipped.append(unusable[-1])
        label = f"{path.name} ({len(out)} entries, SHA-256 {hashlib.sha256(blob).hexdigest()[:16]}...)"
        return cls(out, str(path), skipped, label, refused, unusable)

    @classmethod
    def _unreadable(cls, path: Path, why: str) -> "BootFilesList":
        return cls([], f"{path} (unreadable)", [f"{path.name}: {why}"], f"{path.name} (unreadable)", {}, [f"{path.name}: {why}"])

    @classmethod
    def union(cls, lists: list["BootFilesList"]) -> "BootFilesList":
        seen, out, skipped, refused, unusable = set(), [], first_only(*(lst.skipped for lst in lists)), {}, first_only(*(lst.unusable for lst in lists))
        for lst in lists:
            refused = {**lst.refused, **refused}
            for e in lst.entries:
                if e not in seen:
                    seen.add(e)
                    out.append(e)
        label = lists[0].label if len(lists) == 1 else (
            f"{lists[0].label} + {len(lists) - 1} installed deployment list(s) ({len(out)} entries in all)")
        return cls(out, " + ".join(lst.source for lst in lists), skipped, label, refused, unusable)

    def kernels(self, authenticode_sha256: str) -> list[BootFiles]:
        return [e for e in self.entries if e.vmlinuz_authenticode_sha256 == authenticode_sha256]

    @property
    def newest_release(self) -> str:
        """The newest TGOS release that the list names, or "": how old the list is, for the reader of a result (D-467)."""
        names = [r for e in self.entries for r in e.releases if _RELEASE.fullmatch(r)]
        return max(names, key=lambda r: [int(n) for n in r.split(".")], default="")

    def withdrawal(self, authenticode_sha256: str, files: Sequence[str] = ()) -> tuple[str, str]:
        """Why this kernel is not accepted although an entry names it, as (cause, text), or ("", ""): an entry of any list
        withdraws it (an older deployment's list cannot undo that, review RB-2), or may do so and cannot be read (D-466). One
        that has either digest of the kernel in either place, or the kernel's version, counts too: a file has one of each, and a version is one
        kernel (tools/bootfiles.py verify), so what does not fit is a mistake. `files`:
        SHA-256 digests that end with the kernel file's and the initrd's that started, to name the PC's own release and not
        another one with the same kernel."""
        found = self.kernels(authenticode_sha256)
        same = [authenticode_sha256, *sorted({e.vmlinuz_sha256 for e in found} | {e.kernel_version for e in found})]
        withdrawn = next((e for e in self.entries if e.withdrawn and {e.vmlinuz_authenticode_sha256, e.vmlinuz_sha256, e.kernel_version} & set(same)), None)
        if withdrawn is not None:
            own = next((e.label for e in found if tuple(files)[-1 - len(e.initrd_sha256):] == (e.vmlinuz_sha256, *e.initrd_sha256)),
                       withdrawn.kernel_version)
            return "withdrawn", f"the kernel of {own} was withdrawn: {withdrawn.withdrawn}"
        refused = next((self.refused[d] for d in same if d in self.refused), "")
        if refused:
            return "list unreadable", (f"an entry for the kernel {authenticode_sha256[:16]}... may withdraw it and cannot be read, so "
                                       f"the kernel is not accepted ({refused})")
        if self.unusable:
            return "list unreadable", ("the list may withdraw this kernel in a part that cannot be read, so nothing passes until it is "
                                       f"repaired ({_first(self.unusable)})")
        return "", ""


def local_boot_files_sources() -> list[Path]:
    """LOCAL appraisal on a booted ostree/bootc system: every installed deployment's list (a rollback boots an older
    release, whose list names its own files). Elsewhere, or where the deployments cannot be listed: none. A list that is there
    and cannot be read, or that this account cannot look for, is among them, so that whoever loads it says so (D-466)."""
    try:
        if not OSTREE_BOOTED.exists():
            return []
        return sorted(p for p in (d / DEPLOYMENT_BOOT_FILES for d in OSTREE_DEPLOY_ROOT.glob("*/deploy/*")) if is_there(p))
    except OSError:
        return []


class ListUnreadable(ValueError):
    """A judge's own list that is there and cannot be read, so it judges nobody. The text has its path, for whoever runs the judge; `name` is all that a PC
    reads of it (RB-6)."""

    def __init__(self, path: Path | str, why: object):
        super().__init__(str(why) if str(path) in str(why) else f"{path}: {why}")
        self.name = Path(path).name


def is_there(path: Path) -> bool:
    """Whether something has this path, or it cannot be told: only a path that surely does not exist gives False."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        pass
    return True


def first_only(*parts: list[str]) -> list[str]:
    """What the lists say of themselves, each thing once: the running version's own list is read twice, as the default copy and among those of all versions."""
    return list(dict.fromkeys(p for part in parts for p in part))


def _first(parts: list[str]) -> str:
    """The first two of the parts of a list that cannot be read, for a text."""
    return "; ".join(parts[:2]) + ("; ..." if len(parts) > 2 else "")


# The lists that pinned_or() finds, besides the shim allowlist
LISTS = ("boot-files.json", "grub-allowlist.json", "deployments.json", "kernel-modules.json", "kernel-fixes.json")


def own_list(folder: Path, name: str) -> Path | None:
    """`name` in a folder of lists, whatever state it is in, or None where the folder does not have it. A folder that is there and cannot be looked into,
    such as a link to a disk that is not mounted, has every list: each of them is missing then."""
    return folder / name if is_there(folder / name) or (is_there(folder) and not os.path.isdir(folder)) else None


def pinned_or(wk, name: str, default: Path) -> Path:
    """The list `name` in the folder of lists that belongs to `wk`'s keys, or beside its shim allowlist, whatever state any of them is in, else the
    default copy: a verifier's own copy is never replaced without a word (D-466). Once seen, it stays the one that counts: a file that goes away while
    the verifier runs is a missing list, and a missing list lets nothing pass. What nobody can see, because the folder cannot be looked into at the moment,
    is missing too, and only for that long: the folder may not have such a list."""
    shims = str(getattr(getattr(wk, "shims", None), "source", "") or "")          # " (missing)" may stand behind its name, not behind its folder's
    folders = [getattr(wk, "reference", None), Path(shims).parent if shims else None]
    own = next((p for f in folders if f is not None and f / name != default and (p := own_list(f, name))), None)
    seen = getattr(wk, "own_lists", None)
    if seen is None:
        return own or default
    if own is not None and os.path.lexists(own):
        seen[name] = own
    return own or seen.get(name, default)


def boot_files_for(wk) -> BootFilesList:
    """The list that travels with a WellKnownKeys `wk`: an explicit `wk.bootfiles`, else boot-files.json next to the shim
    allowlist `wk` was loaded with, else the default copy; with the default copy on a booted ostree system, the lists of
    every installed deployment too."""
    explicit = getattr(wk, "bootfiles", None)
    if isinstance(explicit, BootFilesList):
        return explicit
    base = pinned_or(wk, "boot-files.json", DEFAULT_BOOT_FILES)
    primary = BootFilesList.load(base)
    try:
        is_default = Path(base).resolve() == DEFAULT_BOOT_FILES.resolve()
    except OSError:
        is_default = False
    extras = local_boot_files_sources() if is_default else []
    if extras and not is_there(base):           # the running version's own list is gone, and other versions' lists do not speak for it
        primary = BootFilesList._unreadable(base, "missing")
    return BootFilesList.union([primary] + [BootFilesList.load(p) for p in extras]) if extras else primary


@dataclass
class BootFilesFinding:
    ok: bool
    problems: list[str] = field(default_factory=list)
    entry: BootFiles | None = None
    kernel_authenticode: str = ""
    cause: str = ""              # "withdrawn", "list unreadable" or "not listed", where the advice depends on it; "" for the others
    pcr9_kernel_index: int | None = None
    pcr9_initrd: list[str] = field(default_factory=list)


# KI-147: how a file name of GRUB's starts: '/' (the root device) or '(' (a named device, as TGOS's entries are written,
# "(hd0,gpt3)/boot/ostree/..."). GRUB measures a command after it has expanded the variables (grub-core/script/execute.c
# grub_script_execute_cmdline: the expanded words joined by single spaces), so none is left here.
PLAIN_PATH_START = ("/", "(")


# Audit B4-2: the devices whose files GRUB's verifiers return without verifying, and so without measuring (Fedora 45 GRUB
# kern/verifiers.c grub_verifiers_open(): GRUB_DISK_DEVICE_MEMDISK_ID, GRUB_DISK_DEVICE_PROCFS_ID).
UNMEASURED_DEVICES = frozenset({"memdisk", "proc"})


# Review RA4-1: the network devices of GRUB's net module (net/net.c grub_net_open_real: '(<protocol>,<server>)', and
# '(pxe)' or '(pxe:<server>)' for TFTP). A server can answer the same name differently on each read; TGOS never boots its
# kernel or its initrd from a network.
NETWORK_DEVICES = frozenset({"http", "https", "tftp", "pxe"})


def grub_device(path: str) -> str:
    """The device part of a GRUB file name: '(hd0,gpt3)' for '(hd0,gpt3)/boot/...', '' for a name on $root ('/boot/...').
    A '(' without its ')' gives the whole name, which matches no other device."""
    if not path.startswith("("):
        return ""
    end = path.find(")")
    return path if end < 0 else path[:end + 1]


def device_name(path: str) -> str:
    """The disk or protocol name of a GRUB file name's device: 'hd0' for '(hd0,gpt3)/x', 'http' for '(http,host)/x',
    'pxe' for '(pxe:host)/x', '' for a name on $root. GRUB splits a disk name from its partition at the first ','
    (kern/disk.c) and compares disk names with strcmp, so no other spelling opens memdisk or proc."""
    inner = grub_device(path)[1:].removesuffix(")")
    name = inner.split(",", 1)[0]
    return "pxe" if name.startswith("pxe:") else name


def unmeasured_path_problem(unmeasured_paths: list[str]) -> str:
    """Audit B4-1 and review RA4-1 (fourth audit, 2026-12-16; D-124): "" unless PCR 8 shows a GRUB command with a word
    of measured.UNMEASURED_PATH_WORDS. Read in Fedora 45's GRUB source (rhboot fedora-45); no GRUB was run for this.
    - 'gfxterm': with the graphical terminal active and the variable 'theme' set, GRUB's menu code (normal/menu.c
      menu_init -> gfxmenu, gfxmenu/theme_loader.c) opens the theme file whenever it draws a menu; the TPM verifier
      measures it into PCR 9, and no command is measured into PCR 8. After an 'initrd' command that opened nothing (a
      missing file fails before anything is measured), a menu drawn again reads the published initrd as a "theme", and an
      entry that runs no command line ('for x in $nothing; do true; done') lets menu.c run its unmeasured implicit 'boot':
      the kernel starts with no initrd while PCR 8 and PCR 9 look like TGOS's boot.
    - 'normal_exit': ends normal mode; GRUB then runs rescue mode, whose parser measures no command. There the same
      boot needs no menu: 'load_env -f <published initrd>' puts the digest into PCR 9 and 'boot' starts the kernel, and
      'terminal_output gfxterm' selects the graphical terminal without the word reaching PCR 8.
    gfxterm is the only full-screen terminal, the EFI console is registered first (kern/efi/init.c), and normal_exit is the
    only command that ends normal mode (normal/main.c). TGOS's own boot entries use neither word."""
    if not unmeasured_paths:
        return ""
    return (f"PCR 8 shows a GRUB command that opens a way to read files without a measured command "
            f"({', '.join(unmeasured_paths[:3])}): the graphical menu ('gfxterm') reads a theme file, and rescue mode "
            "(after 'normal_exit') runs commands that PCR 8 does not show, so the files after the kernel need not be what "
            "the 'initrd' command gave the kernel")
# D-125 (KI-150): the root= forms that only user space can resolve. Linux 7.3 resolves PARTUUID=, PARTLABEL=, /dev/<name>,
# major:minor and hexadecimal device numbers itself (block/early-lookup.c early_lookup_bdev()), and /dev/nfs, /dev/cifs,
# /dev/ram, mtd* and ubi* (init/do_mounts.c parse_root_device()). A file system's UUID or label is found by udev and
# blkid in the initrd; "UUID=..." and "LABEL=..." start with a letter that is no hexadecimal digit, so the kernel's own
# lookup fails with -EINVAL.
ROOT_NEEDS_INITRD = ("UUID=", "LABEL=")
# File systems that need a block device. With ROOT_DEV unknown, mount_root() tries every rootfstype= that needs NO device
# with the root= text as its source (mount_nodev_root(): tmpfs, ramfs, virtiofs, 9p, nfs, ...); those listed here it
# never tries there, and /dev/root (device 0) cannot be mounted.
ROOTFSTYPE_WITH_DEVICE = frozenset({"btrfs", "xfs", "ext4"})
# x86: with no initrd from the boot loader, the kernel takes physical memory named by these early words as its initrd
# (arch/x86/kernel/setup.c get_ramdisk_image(), init/do_mounts_initrd.c early_initrdmem()).
INITRD_FROM_MEMORY_WORDS = ("initrd", "initrdmem")


def initrd_bypass_problems(cmd) -> list[str]:
    """KI-150 (D-125): why a kernel that GRUB started WITHOUT its initrd could still run a program, from the measured
    command line `cmd` (cmdline.KernelCmdline; the kernel's own parameters, before a bare '--'). [] when it cannot: every
    root= is a file system UUID or label (the kernel cannot find it alone; the last root= is the kernel's, the first may
    be another reader's, so all are judged), every rootfstype= names only file systems with a device, and no initrd= or
    initrdmem= points the kernel at memory. Then such a kernel panics in mount_root() before any user-space program runs,
    and nothing is left to answer a challenge with that boot's PCRs. That also rests on the kernel's build: no built-in
    initramfs (CONFIG_INITRAMFS_SOURCE=""), no built-in command line (CONFIG_CMDLINE_BOOL off) and no embedded bootconfig,
    as read from the 0.1.7 and 0.1.8 images (evidence/fixes/ki150/kernel-config.txt; review RK5-1), and checked in every
    image build and by tools/bootfiles.py since E-254 (kernel_config_problems()).
    K-10 needs this because it cannot prove that GRUB gave the kernel the initrd it measured: GRUB reads files outside
    measured commands in more ways than one (gfxmenu and rescue mode, KI-149; the write hooks of variables that a 'for'
    loop sets, which PCR 8 never shows, KI-150), and Fedora's menu code boots after an entry whose last statement ran no
    command. This rule does not depend on finding each of them."""
    out = []
    roots = cmd.all("root")
    if not roots:
        out.append("the measured command line names no root file system (no root=): TGOS's boot entries name it by "
                   "UUID, which only the initrd can mount, so a kernel started without the initrd stops")
    bad = [r for r in roots if not r.startswith(ROOT_NEEDS_INITRD)]
    if bad:
        out.append(f"root={bad[-1][:80]} names a device that the kernel mounts by itself (PARTUUID=, PARTLABEL=, /dev/..., "
                   "a device number, nfs, cifs, ram, mtd or ubi): if GRUB started the kernel without the published "
                   "initrd, which PCR 9 cannot rule out, the kernel would run that file system's init; TGOS names its "
                   "root by UUID")
    for v in cmd.all("rootfstype"):
        names = v.split(",")
        odd = [n for n in names if n not in ROOTFSTYPE_WITH_DEVICE]
        if odd:
            out.append(f"rootfstype={v[:60]} names {', '.join(repr(n) for n in odd[:3])}, not only btrfs, xfs or ext4: the "
                       "kernel tries a file system that needs no device (tmpfs, virtiofs, 9p, nfs) with the root= text "
                       "as its source, without the initrd")
            break
    words = [k for k, _ in cmd.params if k in INITRD_FROM_MEMORY_WORDS]
    if words:
        out.append(f"'{words[0]}=' on the measured command line: when the boot loader passes no initrd, the x86 kernel "
                   "takes one from the physical memory it names, which no PCR records (arch/x86/kernel/setup.c); TGOS "
                   "never uses it")
    return out


# The commands of Fedora's x86_64 EFI GRUB that load an initrd (grub-core/loader/i386/efi/linux.c registers 'initrd' and
# 'initrdefi'; 'initrd16' exists only in the BIOS build, review RK-1). A subset of measured.GRUB_INITRD_LOADS.
GRUB_INITRD_WORDS = frozenset({"initrd", "initrdefi"})


def initrd_command_problem(after_kernel: list[str | None], files: int, release: str = "the release",
                           kernel_image: str | None = None) -> str:
    """KI-147 (audit 2026-12-16, B-1 to B-3): "" when the GRUB commands measured in PCR 8 after the kernel's command line
    have TGOS's shape, one 'initrd' command whose `files` arguments each start like a file name, else why not. GRUB
    measures every command of its scripts before it runs it, and its 'initrd' takes no options: it opens every argument
    as a file (measuring it into PCR 9) and fails as a whole when one cannot be opened, after which the kernel starts
    without an initrd. So a further command can open, and so measure, the published initrd without giving it to the
    kernel, and an argument that is no file name ('-x', '') makes the command fail after the published file was measured.
    'newc:NAME:PATH' is refused too: Fedora's loader takes it as a file name, upstream's puts PATH into an archive as one
    file named NAME. Audit B4-2: every argument must be on the device of the kernel image that the paired 'linux' command
    opened (`kernel_image`): GRUB's verifiers skip files on the 'memdisk' and 'proc' devices (kern/verifiers.c), so such a
    file reaches the kernel without being measured, while the kernel's own file is in PCR 9. Review RA4-1: neither the
    kernel image nor an argument may be on a network device (a server can answer each read differently).
    What a PASS means: the files after the kernel are the published ones, and the one script command after the kernel's
    command line was an 'initrd' command naming as many files on the kernel's local device. It does not prove that this
    command read them: GRUB can also read files outside measured commands (B4-1, RA4-1: unmeasured_path_problem() refuses
    the two ways found), and when the last command of an entry fails, menu.c does not boot it; a later step does, and that
    step can be unmeasured. GRUB's menu editor (normal/menu_entry.c, Ctrl-X) boots even when the last command failed
    (review RA4-3). What K-10 cannot see either: whether GRUB, after opening the files, could also allocate the memory and
    read them (RK-3); with the menu editor such a failure would boot at once without an initrd. That needs an allocation to
    fail; it was not shown."""
    first = (after_kernel[0] or "") if after_kernel else ""
    word, _, rest = first.partition(" ")
    if len(after_kernel) != 1 or word not in GRUB_INITRD_WORDS:
        shown = ", ".join(repr((b or "an unknown measurement")[:60]) for b in after_kernel[:3]) or "none"
        return (f"after the kernel's command line, PCR 8 holds {len(after_kernel)} GRUB command(s) ({shown}), not "
                "the one 'initrd' command of TGOS's boot entry: another command can open, and so measure, the published "
                "initrd without giving it to the kernel, and a failed 'initrd' command can leave the kernel without one")
    args = rest.split(" ") if rest else []
    odd = next((a for a in args if not a.startswith(PLAIN_PATH_START)), None if args else "")
    if odd is not None:         # no argument at all: GRUB's 'initrd' fails ("filename expected")
        return (f"GRUB's 'initrd' command after 'linux' (PCR 8) has the argument {odd[:80]!r}, which is not a file "
                "name: GRUB opens every argument as a file, so the command fails after the files before it were "
                "measured, and the kernel starts without an initrd (a 'newc:NAME:PATH' argument would instead put the "
                "file into an archive as one named file in GRUB versions that support it)")
    if len(args) != files:
        return (f"GRUB's 'initrd' command after 'linux' (PCR 8) names {len(args)} file(s), but {release} boots with "
                f"{files}: the files in PCR 9 were not all given to the kernel as its initrd")
    unmeasured = next((a for a in args if device_name(a) in UNMEASURED_DEVICES), None)
    if unmeasured is not None:
        return (f"GRUB's 'initrd' command after 'linux' (PCR 8) names {unmeasured[:80]!r}, a file on a device whose files "
                "GRUB never measures (memdisk, proc): the kernel can get it as its initrd without PCR 9 showing it")
    network = next((a for a in [kernel_image or "", *args] if device_name(a) in NETWORK_DEVICES), None)
    if network is not None:
        return (f"GRUB loaded {network[:80]!r} from a network device: a server can answer each read of a name "
                "differently, and TGOS never boots its kernel or its initrd from a network")
    if kernel_image is not None:
        device = grub_device(kernel_image)
        other = next((a for a in args if grub_device(a) != device), None)
        if other is not None:
            return (f"GRUB's 'initrd' command after 'linux' (PCR 8) names {other[:80]!r}, which is not on the device of "
                    f"the kernel image {kernel_image[:80]!r}: GRUB does not measure files on some devices (memdisk, proc), "
                    "so the kernel can get an initrd that PCR 9 does not show")
    return ""


def boot_files_finding(pcr9: list[tuple[int, str]], kernel_authenticode: str | None,
                       reference: BootFilesList, after_kernel: list[str | None] | None = None,
                       unmeasured_paths: list[str] | None = None, kernel_image: str | None = None,
                       kernel_cmdline=None, own_list: bool = False) -> BootFilesFinding:
    """Judge one boot's kernel and initrd against `reference`. `pcr9`: (event index, SHA-256 hex) of every PCR 9
    extension in log order (what replay binds); `kernel_authenticode`: the PCR 4 application GRUB had shim verify;
    `after_kernel`: the GRUB commands measured in PCR 8 after the kernel's command line (None for a measurement whose
    string is unknown), or None where no GRUB command is known (then not compared; initrd_command_problem() for the
    rule). `unmeasured_paths`: the PCR 8 commands with a word that opens an unmeasured path (unmeasured_path_problem());
    `kernel_image`: the
    file the paired 'linux' command opened, whose device the initrd files must be on (B4-2); `kernel_cmdline`: the
    measured command line (cmdline.KernelCmdline), which must leave a kernel without its initrd no way to run a program
    (initrd_bypass_problems(), D-125); without it (None) a GRUB boot does not pass (review RK5-2).
    `own_list`: the list belongs to the PC itself, whose installed versions it names; any other list may be older than the PC's
    release, and then a file that it does not name need not have been changed by anyone (D-467)."""
    f = BootFilesFinding(ok=False, kernel_authenticode=kernel_authenticode or "")
    if not reference.entries:
        f.cause = "list unreadable"
        f.problems.append(f"no reference values for the kernel and the initrd ({reference.label}): nothing can be compared, so nothing "
                          "passes" + (f" ({_first(reference.skipped)})" if reference.skipped else ""))
        return f
    if not kernel_authenticode:
        f.cause = "no kernel"
        f.problems.append("no kernel on TGOS's boot path in PCR 4 (shim -> GRUB -> kernel), so no kernel to compare")
        return f
    kernels = reference.kernels(kernel_authenticode)
    f.cause, why = reference.withdrawal(kernel_authenticode, [d for _, d in pcr9])
    if f.cause:
        f.problems.append(why)
        return f
    age = "" if own_list else f"; the newest release it names is {reference.newest_release or 'unknown'}"        # its image's own entry is no release
    unread = (f". The list has {len(reference.skipped)} part(s) that cannot be read, and one of them may be for this start "
              f"({_first(reference.skipped)})") if reference.skipped else ""
    if not kernels:
        f.cause = "not listed"
        f.problems.append(f"the kernel (PCR 4 Authenticode {kernel_authenticode[:16]}...) is not the kernel of a "
                          f"published TGOS release in {reference.label}{age}" + unread +
                          ("" if own_list else ". Either the PC runs a release that this list does not name yet, or a developer build, or "
                                               "it runs another kernel"))
        return f
    accepted = kernels
    file_digests = {e.vmlinuz_sha256 for e in accepted}
    at = [i for i, (_, d) in enumerate(pcr9) if d in file_digests]
    if not at:
        f.cause = "" if own_list or not pcr9 else "not listed"
        f.problems.append(f"PCR 9 holds no measurement of the kernel file of {accepted[0].label}: GRUB did not load "
                          "this kernel's file, or PCR 9 was not bound" +
                          (f", or the PC runs a release that this list does not name yet, with the same kernel signed again{age}{unread}" if f.cause else ""))
        return f
    if len(at) > 1:
        f.problems.append(f"the kernel file is measured {len(at)} times in PCR 9 (#{', #'.join(str(pcr9[i][0]) for i in at[:4])}):"
                          " GRUB reads it once; a second read or an extension after boot cannot be told apart")
        return f
    pos = at[0]
    f.pcr9_kernel_index = pcr9[pos][0]
    after = [d for _, d in pcr9[pos + 1:]]
    f.pcr9_initrd = after
    kernel_digest = pcr9[pos][1]
    same = [e for e in accepted if e.vmlinuz_sha256 == kernel_digest and list(e.initrd_sha256) == after]
    match = same[0] if same else None
    if match is not None and match.report_refusal:          # the earliest day of any installed version's list counts, as for a GRUB build (D-332)
        match = replace(match, report_refusal=min((e.report_refusal for e in same if e.report_refusal), key=lambda r: r.first_day))
    if match is None:
        wanted = sorted({e.initrd_sha256 for e in accepted if e.vmlinuz_sha256 == kernel_digest})
        if not after:
            f.problems.append("PCR 9 holds no initrd after the kernel file")
        elif any(tuple(after[:len(w)]) == w for w in wanted):
            n = next(len(w) for w in wanted if tuple(after[:len(w)]) == w)
            f.problems.append(f"PCR 9 holds {len(after) - n} more measurement(s) after the published initrd "
                              f"(#{', #'.join(str(i) for i, _ in pcr9[pos + 1 + n:pos + 4 + n])}): a further initrd "
                              "file overrides the published one, or PCR 9 was extended after boot")
        else:
            f.cause = "not listed"
            f.problems.append(f"the initrd measured after the kernel file (PCR 9 #{pcr9[pos + 1][0]}, SHA-256 "
                              f"{after[0][:16]}...) is no initrd that {reference.label} names for the kernel "
                              f"{accepted[0].kernel_version}{age}{unread}. " +
                              ("The list is this PC's own and names the initrd of each installed version, so this one was exchanged "
                               "or built on this PC (rpm-ostree initramfs --enable)" if own_list and not unread else
                               "Otherwise the initrd was exchanged or built on this PC (rpm-ostree initramfs --enable)" if own_list else
                               "Either the PC runs a release that this list does not name yet, or a developer build, or the initrd was "
                               "exchanged or built on the PC (rpm-ostree initramfs --enable); the list cannot tell which"))
        return f
    problem = ((unmeasured_path_problem(unmeasured_paths or [])
                or initrd_command_problem(after_kernel, len(match.initrd_sha256), match.label, kernel_image)
                or ("; ".join(initrd_bypass_problems(kernel_cmdline)) if kernel_cmdline is not None else
                    "the measured kernel command line is not known, so it cannot be shown that a kernel started without "
                    "its initrd stops before user space (D-125)"))
               if after_kernel is not None else "")
    if problem:                 # RB-5, KI-147, B4-1, B4-2, RA4-1, KI-150
        f.problems.append(problem)
        return f
    f.ok, f.entry = True, match
    return f


# --- the build's gate (image/build/build.sh) and the tool's reader -----------------------------------------------------
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def image_boot_files(root: Path) -> list[dict]:
    """The kernel and initramfs of every /usr/lib/modules/<version>/ of an image root that holds both, with the
    kernel's PCR 4 (Authenticode) and PCR 9 (file) digests. AuthenticodeError if a vmlinuz is no PE image."""
    out = []
    for d in sorted((Path(root) / "usr/lib/modules").glob("*")):
        vmlinuz, initrd = d / "vmlinuz", d / "initramfs.img"
        if any(p.is_symlink() for p in (d, vmlinuz, initrd)):
            raise ValueError(f"{d.name}: a symbolic link among vmlinuz and initramfs.img (a mounted image's absolute link "
                             "would read this machine's file); not read")
        if vmlinuz.is_file() and initrd.is_file():
            data = vmlinuz.read_bytes()
            out.append({"kernel_version": d.name, "vmlinuz_sha256": hashlib.sha256(data).hexdigest(),
                        "vmlinuz_authenticode_sha256": authenticode_digest(data).hex(), "vmlinuz_size": len(data),
                        "initrd": [{"sha256": sha256_file(initrd), "size": initrd.stat().st_size}]})
    return out


# D-125 (initrd_bypass_problems) holds only for a kernel built without an initramfs of its own (which would start user
# space with no initrd file at all), without kernel parameters of its own and without an embedded boot configuration (both
# add parameters that GRUB's measured command line does not show). The kernels of 0.1.7, 0.1.8 and the bases of the next
# build are built that way (evidence/fixes/ki150/kernel-config.txt, E-254). The image build (check_image_root) and
# tools/bootfiles.py read the kernel's own record of its build, usr/lib/modules/<version>/config from the same kernel-core
# package, and refuse any other. Kconfig writes each visible option of a build, on or off, so the options that are always
# visible on x86-64 (REQUIRED, OFF, and BOOT_CONFIG_EMBED when BOOT_CONFIG is on) must be named; a file that does not
# name them is not taken. The record is what the package says about its kernel. Since E-371 (review RG-3 of E-254) it is
# also compared with the config the kernel carries inside (CONFIG_IKCONFIG=y, embedded_kernel_config()): the file is taken
# only when it is that one byte for byte, which catches a package whose file and kernel differ. What is read is the
# compressed kernel that vmlinuz's setup header names. The boot code finds its kernel by its own link-time addresses, not
# by that header, so a vmlinuz crafted to name another payload is not caught here; the kernel's digest in boot-files.json
# pins the file itself.
KERNEL_CONFIG_REQUIRED = {
    "CONFIG_X86_64": ("y", "an x86-64 kernel (D-125 follows the x86 kernel's code)"),
    "CONFIG_BLK_DEV_INITRD": ("y", "initrd support (D-125 was shown for kernels that have it)"),
    "CONFIG_INITRAMFS_SOURCE": ('""', "no initramfs of its own: a built-in one runs its /init with no initrd file"),
    "CONFIG_IKCONFIG": ("y", "the kernel carries its config inside, so the file is shown to be this kernel's (E-371)"),
}
KERNEL_CONFIG_OFF = {
    "CONFIG_CMDLINE_BOOL": "no kernel parameters of its own, which GRUB's measured command line would not show",
}
KERNEL_CONFIG_ABSENT = {          # set only when an option above is on; any value is refused
    "CONFIG_CMDLINE": "kernel parameters of its own",
    "CONFIG_CMDLINE_OVERRIDE": "kernel parameters of its own that replace the boot loader's",
    "CONFIG_BOOT_CONFIG_EMBED": "an embedded boot configuration, which adds kernel parameters",
    "CONFIG_BOOT_CONFIG_EMBED_FILE": "an embedded boot configuration, which adds kernel parameters",
}
# E-255 (D-126): the build options that a check's PASS takes for granted. Each check reads a measured word that a kernel
# built otherwise ignores without a sound, so with one of these different the check would pass on a kernel that does
# not do what its measured command line asks for. option -> (value, the check, why). The published kernels have them all
# (evidence/fixes/kernel-build-facts/). Every CONFIG_ option that the code under src/tgos/ or image/build/*.py names is
# either here, in the D-125 tables above, or in KERNEL_CONFIG_NOT_GATED with the reason it needs no gate
# (tests/test_kernel_build_facts.py keeps them in step; an assumption written without its CONFIG_ name escapes that scan).
KERNEL_CONFIG_CHECKS = {
    "CONFIG_MODULE_SIG": ("y", "K-2", "module.sig_enforce=1 and lockdown=integrity enforce module signatures only in a "
                                      "kernel built with module signing (kernel/module/signing.c)"),
    "CONFIG_SECURITY_LOCKDOWN_LSM": ("y", "K-3", "lockdown=integrity does nothing in a kernel without the lockdown LSM"),
    "CONFIG_SECURITY_LOCKDOWN_LSM_EARLY": ("y", "K-3", "K-3 does not ask for 'lockdown' in lsm=; only the early lockdown LSM "
                                                       "is active whatever lsm= lists (security/lockdown/lockdown.c)"),
    "CONFIG_BPF_LSM": ("y", "K-5", "the kernel silently skips 'bpf' in lsm= when the BPF LSM is not built in"),
    "CONFIG_SYSCTL": ("y", "K-4", "the measured sysctl.* words, kernel.kexec_load_disabled among them, are applied only "
                                  "by fs/proc/proc_sysctl.c do_sysctl_args(), which Linux 7.3 builds only with CONFIG_SYSCTL"),
    "CONFIG_INTEL_IOMMU": ("y", "IO-1", "intel_iommu=on turns on VT-d only in a kernel with the VT-d driver"),
    "CONFIG_AMD_IOMMU": ("y", "IO-1", "amd_iommu=force_isolation acts only in a kernel with the AMD-Vi driver"),
    "CONFIG_RANDOMIZE_BASE": ("y", "K-8 (shown, not counted)", "a kernel without KASLR has none for K-8 to find on"),
}
# The CONFIG_ options that the policy code names but that need no gate, and why.
KERNEL_CONFIG_NOT_GATED = {
    "CONFIG_LSM": "only local status reads the running kernel's default list (a remote K-5 needs a measured lsm= with bpf); "
                  "image/build/gen-kargs.py builds the protected lsm= from it",
    "CONFIG_IMA_DEFAULT_HASH": "an ima_hash= the kernel rejects keeps this default; the seal reads the boot_aggregate's "
                               "algorithm from the log and takes only SHA-256, -384 or -512 (eventlog/ima.py), so another "
                               "default fails closed (review RF-1)",
    "CONFIG_INTEL_IOMMU_DEFAULT_ON": "IO-1 asks for intel_iommu=on on the measured line, so the default does not count",
    "CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT": "K-3 asks for an explicit lockdown=integrity; implicit lockdown is not taken",
    "CONFIG_MODULE_SIG_FORCE": "K-2 asks for module.sig_enforce=1 or lockdown=integrity; forced enforcement is only stricter",
    "CONFIG_IMA": "without IMA, PCR 10 holds no boot_aggregate and the seal fails (fail closed)",
    "CONFIG_IMA_MEASURE_PCR_IDX": "another PCR leaves PCR 10 without the boot_aggregate and the seal fails (fail closed)",
    "CONFIG_IMA_INIT_LATE_SYNC": "seal_params names IMA's initcall under both settings (_IMA_INITCALLS)",
    "CONFIG_KALLSYMS": "without it initcall_blacklist= matches no name, which only takes effects away",
    "CONFIG_CRASH_DUMP": "ima=off acts only with elfcorehdr=, which seal_params refuses on a protected line",
    "CONFIG_TCG_TIS": "without a TPM driver IMA runs in TPM-bypass and the seal fails (fail closed)",
    "CONFIG_TCG_CRB": "without a TPM driver IMA runs in TPM-bypass and the seal fails (fail closed)",
    "CONFIG_X86_ACPI_CPUFREQ": "names a harmless initcall, built in or a module",
    "CONFIG_CRYPTO_USER_API_AEAD": "blacklisting the AF_ALG initcalls only takes attack surface away",
    "CONFIG_KGDB": "K-6 refuses every kgdb and kdb word whatever the kernel has",
    "CONFIG_VIRTIO_MMIO_CMDLINE_DEVICES": "K-6 refuses virtio_mmio.device= whatever the kernel has",
    "CONFIG_GART_IOMMU": "iommu=<number> sizes the K8 GART aperture, which is not VT-d or AMD-Vi, so IO-1's answer stays",
}
KERNEL_CONFIG_LIMIT = 4 << 20     # a kernel's config is about 300 KB
_CONFIG_SET = re.compile(r"(CONFIG_[A-Za-z0-9_]+)=(.*)")
_CONFIG_OFF = re.compile(r"# (CONFIG_[A-Za-z0-9_]+) is not set")


def kernel_config_problems(text: str) -> list[str]:
    """Why a kernel built with this Kconfig file (usr/lib/modules/<version>/config) is not one that D-125 holds for, or
    one whose build a check's PASS takes for granted (D-126). [] when it is: see KERNEL_CONFIG_REQUIRED, _OFF, _ABSENT and
    _CHECKS. An option named twice is refused (Kconfig reads the last
    one; a file written by Kconfig names each once)."""
    values: dict[str, str] = {}
    off: set[str] = set()
    problems = []
    for line in text.splitlines():
        m = _CONFIG_SET.fullmatch(line) or _CONFIG_OFF.fullmatch(line)
        if not m:
            continue
        key = m[1]
        if key in values or key in off:
            problems.append(f"{key} is named twice")
        if m.re is _CONFIG_SET:
            values[key] = m[2]
        else:
            off.add(key)
    for key, (want, why) in KERNEL_CONFIG_REQUIRED.items():
        if values.get(key) != want:
            got = f"{key}={values[key][:60]}" if key in values else f"{key} {'is not set' if key in off else 'is not named'}"
            problems.append(f"{got}; D-125 needs {key}={want}: {why}")
    for key, why in KERNEL_CONFIG_OFF.items():
        if key not in off:
            got = f"{key}={values[key][:60]}" if key in values else f"{key} is not named"
            problems.append(f"{got}; D-125 needs '# {key} is not set': {why}")
    for key, why in KERNEL_CONFIG_ABSENT.items():
        if key in values:
            problems.append(f"{key}={values[key][:60]}: {why}; D-125 needs none")
    for key, (want, check, why) in KERNEL_CONFIG_CHECKS.items():
        if values.get(key) != want:
            got = f"{key}={values[key][:60]}" if key in values else f"{key} {'is not set' if key in off else 'is not named'}"
            problems.append(f"{got}; {check} needs {key}={want}: {why} (D-126)")
    if values.get("CONFIG_BOOT_CONFIG") == "y" and "CONFIG_BOOT_CONFIG_EMBED" not in off | values.keys():
        problems.append("CONFIG_BOOT_CONFIG_EMBED is not named, though CONFIG_BOOT_CONFIG=y makes Kconfig write it: "
                        "nothing shows that no boot configuration is embedded (review RG-2)")
    return problems


# E-371: the config a kernel carries inside. With CONFIG_IKCONFIG=y, kernel/configs.c puts the build's .config, gzip
# compressed, between the markers IKCFG_ST and IKCFG_ED into the kernel's read-only data (scripts/extract-ikconfig reads
# it the same way). An x86 vmlinuz is a bzImage: its setup header ("HdrS" at 0x202, boot protocol 2.08 or later) names
# the compressed kernel (payload_offset and payload_length at 0x248, counted from the end of the setup sectors). The
# kernel's own decompressor (arch/x86/boot/compressed/misc.c) reads one stream (the first zstd frame) and takes the last
# 4 bytes of the payload as the kernel's size: gzip's own size field, or the size the build appends after an xz or zstd
# stream. So the payload is taken only when it is one stream followed by nothing (gzip) or by that size (xz, zstd) and
# unpacks to that size; the config blob only when it is one gzip stream. Fedora's kernels use zstd. The kernel of 0.1.8
# carries the same bytes as its config file (evidence/fixes/kernel-embedded-config/).
VMLINUX_LIMIT = 512 << 20         # the kernel of 0.1.8 is 78 MiB uncompressed
XZ_MEMLIMIT = 256 << 20           # the kernel's xz uses a 32 MiB dictionary (scripts/xz_wrap.sh)
ZSTD_PROGRAM_TIMEOUT = 120        # seconds; the kernel of 0.1.8 takes under 1
_IKCFG = (b"IKCFG_ST", b"IKCFG_ED")
_PAYLOAD_MAGIC = {b"\x1f\x8b": "gzip", b"\xfd7zXZ\x00": "xz", b"\x28\xb5\x2f\xfd": "zstd"}


def _zstd_module():
    for name in ("compression.zstd", "backports.zstd"):     # Python 3.14, or the backport on 3.13
        try:
            return __import__(name, fromlist=["ZstdDecompressor"])
        except ImportError:
            continue
    return None


def _zstd_frame_size(data: bytes) -> int:
    """The length of the zstd frame at the start of `data` (RFC 8878 3.1.1), which is all the kernel reads; ValueError
    when it is cut or malformed."""
    if len(data) < 6 or data[:4] != b"\x28\xb5\x2f\xfd":
        raise ValueError("its zstd frame is cut")
    fhd = data[4]
    if fhd & 0x08:
        raise ValueError("its zstd frame header sets the reserved bit")
    single, dict_flag, fcs_flag = (fhd >> 5) & 1, fhd & 3, fhd >> 6
    pos = 5 + (not single) + (0, 1, 2, 4)[dict_flag] + (single, 2, 4, 8)[fcs_flag]
    while True:
        if pos + 3 > len(data):
            raise ValueError("its zstd frame is cut")
        block = int.from_bytes(data[pos:pos + 3], "little")
        if (block >> 1) & 3 == 3:
            raise ValueError("its zstd frame holds a block of the reserved type")
        pos += 3 + (1 if (block >> 1) & 3 == 1 else block >> 3)
        if block & 1:
            break
    pos += 4 * ((fhd >> 2) & 1)                              # the content checksum
    if pos > len(data):
        raise ValueError("its zstd frame is cut")
    return pos


def _zstd_program(frame: bytes, limit: int) -> bytes:
    """One zstd frame, decompressed by the zstd program where Python has no zstd module: its output is read in pieces,
    and the program is stopped past `limit` bytes or `ZSTD_PROGRAM_TIMEOUT` seconds. ValueError otherwise."""
    if not shutil.which("zstd"):
        raise ValueError("it is zstd, and neither Python's zstd module nor the zstd program is here")
    out = bytearray()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "payload.zst"
            path.write_bytes(frame)
            with subprocess.Popen(["zstd", "-dcq", "--", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL) as proc:
                fired: list[bool] = []
                timer = threading.Timer(ZSTD_PROGRAM_TIMEOUT, lambda: fired.append(True) or proc.kill())
                timer.start()
                try:
                    while len(out) <= limit and (piece := proc.stdout.read(min(1 << 20, limit + 1 - len(out)))):
                        out += piece
                    if len(out) > limit:
                        proc.kill()
                    code = proc.wait()
                finally:
                    timer.cancel()
    except OSError as exc:
        raise ValueError(f"the zstd program could not be run ({exc.strerror or exc})") from None
    if len(out) > limit:
        raise ValueError(f"its zstd stream is larger than {limit} bytes")
    if fired:
        raise ValueError(f"the zstd program did not finish in {ZSTD_PROGRAM_TIMEOUT} s")
    if code != 0:
        raise ValueError("its zstd stream is damaged (the zstd program refused it)")
    return bytes(out)


def _inflate(data: bytes, kind: str, limit: int) -> tuple[bytes, bytes]:
    """The one stream of `kind` at the start of `data`, decompressed whole to at most `limit` bytes, and what follows it;
    ValueError otherwise."""
    if kind == "zstd" and _zstd_module() is None:
        size = _zstd_frame_size(data)
        return _zstd_program(data[:size], limit), data[size:]
    d = {"gzip": lambda: zlib.decompressobj(31), "xz": lambda: lzma.LZMADecompressor(lzma.FORMAT_XZ, XZ_MEMLIMIT),
         "zstd": lambda: _zstd_module().ZstdDecompressor()}[kind]()
    try:
        out = d.decompress(data, limit + 1)
    except Exception as exc:                                 # zlib.error, lzma.LZMAError, the zstd module's own error
        raise ValueError(f"its {kind} stream is damaged ({exc})") from None
    if len(out) > limit:
        raise ValueError(f"its {kind} stream is larger than {limit} bytes")
    if not d.eof:
        raise ValueError(f"its {kind} stream ends early")
    return out, d.unused_data


def embedded_kernel_config(vmlinuz: bytes) -> bytes:
    """The config file that an x86 kernel carries inside (CONFIG_IKCONFIG=y), from its bzImage payload. ValueError with
    the reason when it cannot be read or is not there."""
    if len(vmlinuz) < 0x250 or vmlinuz[0x202:0x206] != b"HdrS":
        raise ValueError("vmlinuz is no x86 bzImage (no setup header)")
    if struct.unpack_from("<H", vmlinuz, 0x206)[0] < 0x208:
        raise ValueError("vmlinuz's boot protocol is older than 2.08, which names the compressed kernel")
    start = ((vmlinuz[0x1f1] or 4) + 1) * 512 + struct.unpack_from("<I", vmlinuz, 0x248)[0]
    length = struct.unpack_from("<I", vmlinuz, 0x24c)[0]
    if length < 8 or start + length > len(vmlinuz):
        raise ValueError("the compressed kernel that vmlinuz's setup header names is too short or lies outside the file")
    payload = vmlinuz[start:start + length]
    kind = next((k for magic, k in _PAYLOAD_MAGIC.items() if payload.startswith(magic)), None)
    if kind is None:
        raise ValueError(f"the compressed kernel starts with {payload[:6].hex()}, not gzip, xz or zstd; not read")
    size = struct.unpack("<I", payload[-4:])[0]
    try:
        image, rest = _inflate(payload if kind == "gzip" else payload[:-4], kind, VMLINUX_LIMIT)
    except ValueError as exc:
        raise ValueError(f"the compressed kernel cannot be read: {exc}") from None
    if rest:
        raise ValueError(f"the compressed kernel holds {len(rest)} bytes after its {kind} stream, which the kernel does "
                         "not read; not read")
    if len(image) != size:
        raise ValueError(f"the compressed kernel unpacks to {len(image)} bytes, not the {size} that its last 4 bytes "
                         "name; not read")
    st, ed = (image.count(m) for m in _IKCFG)
    if st == 0 and ed == 0:
        raise ValueError("the kernel carries no config inside (no IKCFG_ST: CONFIG_IKCONFIG is off or a module), so "
                         "nothing shows that the config file is this kernel's (E-371)")
    if st != 1 or ed != 1 or image.index(_IKCFG[1]) < image.index(_IKCFG[0]):
        raise ValueError(f"the kernel holds IKCFG_ST {st} and IKCFG_ED {ed} times, not once each in that order; not read")
    blob = image[image.index(_IKCFG[0]) + 8:image.index(_IKCFG[1])]
    if not blob.startswith(b"\x1f\x8b"):
        raise ValueError("the config inside the kernel is not gzip; not read")
    try:
        config, rest = _inflate(blob, "gzip", KERNEL_CONFIG_LIMIT)
    except ValueError as exc:
        raise ValueError(f"the config inside the kernel cannot be read: {exc}") from None
    if rest:
        raise ValueError(f"the config inside the kernel has {len(rest)} bytes after its gzip stream, which "
                         "/proc/config.gz would show too; not read")
    return config


def kernel_config_match_problems(vmlinuz: bytes, config: bytes) -> list[str]:
    """[] when `config` is byte for byte the config `vmlinuz` carries inside (E-371); otherwise why not."""
    try:
        inside = embedded_kernel_config(vmlinuz)
    except ValueError as exc:
        return [str(exc)]
    if inside == config:
        return []
    mine, theirs = config.decode("utf-8", "replace").splitlines(), inside.decode("utf-8", "replace").splitlines()
    extra, missing = Counter(mine) - Counter(theirs), Counter(theirs) - Counter(mine)
    if not extra and not missing:
        return ["the config file is not the config the kernel carries inside (CONFIG_IKCONFIG): the same lines in another "
                "order or with other line ends; the options judged would not be this kernel's (E-371)"]

    def lines(diff: Counter, order: list[str]) -> str:
        n = sum(diff.values())
        first = next((line for line in order if diff[line]), None)
        shown = f", first {first[:80] + (' ...' if len(first) > 80 else '')!r}" if first is not None else ""
        return f"{n} line{'' if n == 1 else 's'}{shown}"
    return [f"the config file is not the config the kernel carries inside (CONFIG_IKCONFIG): only the file has "
            f"{lines(extra, mine)}; only the kernel's has {lines(missing, theirs)}; the options judged would not be this "
            "kernel's (E-371)"]


def kernel_config_file_problems(path: Path, vmlinuz: bytes) -> list[str]:
    """kernel_config_problems() of a kernel's config file in an image root; a missing, linked or oversized file is a
    problem, too (nothing then shows how the kernel was built). The file must also be the config that `vmlinuz`, the
    kernel's file, carries inside (kernel_config_match_problems, E-371)."""
    if path.is_symlink():
        return [f"{path.name} is a symbolic link (a mounted image's absolute link would read this machine's file); not read"]
    if not path.is_file():
        return [f"no {path.name} next to vmlinuz, so nothing shows how the kernel was built (D-125)"]
    if path.stat().st_size > KERNEL_CONFIG_LIMIT:
        return [f"{path.name} is larger than {KERNEL_CONFIG_LIMIT} bytes; not read"]
    data = path.read_bytes()
    problems = kernel_config_problems(data.decode("utf-8", errors="replace"))
    return problems + kernel_config_match_problems(vmlinuz, data)


@dataclass(frozen=True)
class BaseKernel:
    """The kernel of a base that the next build stands on, before any version of TGOS with it is published (D-572). It names no
    initramfs: the base's own is no file of TGOS, and the build's is known only once it is built (D-115)."""
    image: str
    kernel_version: str
    vmlinuz_sha256: str
    vmlinuz_authenticode_sha256: str
    vmlinuz_size: int
    base: str = ""

    def is_kernel_of(self, image: str, found: dict) -> bool:
        """Whether this is the kernel `found` (one of image_boot_files()) of the edition `image`: the same version, file digest,
        Authenticode digest and size. The base is not compared: the build does not know which base the repository pins."""
        return (self.image == image and self.kernel_version == found["kernel_version"] and self.vmlinuz_sha256 == found["vmlinuz_sha256"]
                and self.vmlinuz_authenticode_sha256 == found["vmlinuz_authenticode_sha256"] and self.vmlinuz_size == found["vmlinuz_size"])


BASE_KERNEL_KEYS = frozenset(("image", "kernel_version", "base", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "vmlinuz_size"))


def load_base_kernels(path: Path | str = DEFAULT_BASE_KERNELS) -> tuple[list[BaseKernel], list[str]]:
    """(kernels, problems) of data/reference/base-kernels.json. Only the image build and the tools read it: it lets a build name its
    own initramfs for a kernel that the list of boot files does not hold yet (own_initramfs_entries), and nothing else. A file that
    is not there gives no kernel and no problem, and so does one that names no kernel. Anything else that is wrong gives no kernel at
    all and says why, and the build stops on it (image/build/build.sh section 8b): a list that can be read in part is not half
    trusted. That holds for a symbolic link (a checkout's link would read another file), for anything that is no regular file, for a
    file of more than BASE_KERNELS_LIMIT bytes, which is not read, and for a second kernel of one edition. A problem names the file
    and never its path, and where it can, the edition whose kernel is at fault."""
    path = Path(path)
    try:
        found = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return [], []
    except OSError as exc:
        return [], [f"{path.name}: {type(exc).__name__}: {exc.strerror or 'cannot be looked at'}"]
    if stat.S_ISLNK(found.st_mode):
        return [], [f"{path.name}: a symbolic link; not read"]
    if not stat.S_ISREG(found.st_mode):
        return [], [f"{path.name}: not a regular file; not read"]
    if found.st_size > BASE_KERNELS_LIMIT:
        return [], [f"{path.name}: larger than {BASE_KERNELS_LIMIT} bytes; not read"]
    try:
        with open(path, "rb") as fh:
            blob = fh.read(BASE_KERNELS_LIMIT + 1)
        if len(blob) > BASE_KERNELS_LIMIT:              # it grew after the look at its size
            return [], [f"{path.name}: larger than {BASE_KERNELS_LIMIT} bytes; not read"]
        data = strict_json_loads(blob.decode("utf-8"))
    except OSError as exc:
        return [], [f"{path.name}: {type(exc).__name__}: {exc.strerror or 'cannot be read'}"]
    except ValueError as exc:
        return [], [f"{path.name}: {type(exc).__name__}: {str(exc)[:200]}"]
    if not isinstance(data, dict) or data.get("format") != BASE_KERNELS_FORMAT or not isinstance(data.get("kernels"), list):
        return [], [f"{path.name}: not a {BASE_KERNELS_FORMAT} file"]
    if set(data) - {"format", "description", "kernels"}:
        return [], [f"{path.name}: an unknown key"]
    if len(data["kernels"]) > MAX_BASE_KERNELS:
        return [], [f"{path.name}: more than {MAX_BASE_KERNELS} kernels; an edition has one pinned base"]
    out = []
    for i, raw in enumerate(data["kernels"]):
        whose = f"{path.name} kernel {i}" + (f" ({raw['image']})" if isinstance(raw, dict) and raw.get("image") in IMAGES.values() else "")
        if not isinstance(raw, dict) or set(raw) - BASE_KERNEL_KEYS:
            return [], [f"{whose}: not an object, or an unknown key"]
        text = {k: raw.get(k) for k in ("image", "kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "base")}
        if (any(not isinstance(v, str) or not v or len(v) > _TEXT_LIMIT for v in text.values()) or text["image"] not in IMAGES.values()
                or not _KVER.fullmatch(text["kernel_version"]) or not _HEX64.fullmatch(text["vmlinuz_sha256"])
                or not _HEX64.fullmatch(text["vmlinuz_authenticode_sha256"])):
            return [], [f"{whose}: a value is missing or not of the expected form"]
        size = raw.get("vmlinuz_size")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            return [], [f"{whose}: 'vmlinuz_size' is not a size"]
        if any(k.image == text["image"] for k in out):
            return [], [f"{path.name}: more than one kernel for {text['image']}; an edition has one pinned base"]
        out.append(BaseKernel(**text, vmlinuz_size=size))
    return out, []


def named_beside_the_list(image: str, found: dict, reference: BootFilesList, base_kernels: Sequence[BaseKernel]) -> str:
    """For the build's report (image/build/build.sh section 8b): what there is to say of a kernel of the image, `found`, that
    `base_kernels` names for `image`, and "" for every other kernel. Without this line the report of a build on a new base reads like
    that of a build on a kernel that a version of TGOS has had: both show the kernel with an entry in the image's own list."""
    if not any(k.is_kernel_of(image, found) for k in base_kernels):
        return ""
    versions = sorted({r for e in reference.entries for r in e.releases if not r.startswith(BUILD_RELEASE_PREFIX) and e.image == image
                       and (e.kernel_version, e.vmlinuz_sha256, e.vmlinuz_authenticode_sha256)
                       == (found["kernel_version"], found["vmlinuz_sha256"], found["vmlinuz_authenticode_sha256"])})
    if versions:
        return (f"kernel named by {DEFAULT_BASE_KERNELS.name} (D-572), which the list holds too, for {', '.join(versions)}: "
                "the name is left over (tools/bootfiles.py verify)")
    return (f"kernel named by {DEFAULT_BASE_KERNELS.name} (D-572): the list holds no version of TGOS with it yet, so its entry "
            "here is this build's own")


def check_image_root(root: Path, image: str, reference: BootFilesList) -> list[str]:
    """Why the image at `root` is not covered by `reference` (empty: every kernel and initramfs it holds is listed for
    `image`, not withdrawn, and every kernel was built as D-125 needs). The build stops on any reason: an image whose own
    files are not published boots to K-10 FAIL, and K-10's D-125 rule says nothing about a kernel built otherwise."""
    try:
        found = image_boot_files(root)
    except ValueError as exc:             # a symbolic link, or a vmlinuz that is no PE image (AuthenticodeError)
        return [str(exc)]
    if not found:
        return [f"no /usr/lib/modules/<version>/ with vmlinuz and initramfs.img under {root}"]
    problems = []
    for b in found:
        kdir = Path(root) / "usr/lib/modules" / b["kernel_version"]
        problems += [f"{image} {b['kernel_version']}: {p}"
                     for p in kernel_config_file_problems(kdir / "config", (kdir / "vmlinuz").read_bytes())]
        initrd = tuple(f["sha256"] for f in b["initrd"])
        listed = [e for e in reference.entries if e.image == image and e.kernel_version == b["kernel_version"]
                  and e.vmlinuz_sha256 == b["vmlinuz_sha256"] and e.initrd_sha256 == initrd
                  and e.vmlinuz_authenticode_sha256 == b["vmlinuz_authenticode_sha256"]]
        if not listed:
            # What to do is not "add the base's values": the base's own initramfs is no file of TGOS (D-571), and the tool run
            # without --only-a-new-kernel would write it into the list as a version's.
            problems.append(f"{image} {b['kernel_version']}: vmlinuz {b['vmlinuz_sha256']} (Authenticode "
                            f"{b['vmlinuz_authenticode_sha256']}) with initramfs {initrd[0]} is not in "
                            f"{reference.label} for {image}: for a new base run tools/new-base.py (tools/bootfiles.py add "
                            "--only-a-new-kernel), for a release add the version's own files (docs/build-and-test.md)")
        else:
            cause, why = reference.withdrawal(b["vmlinuz_authenticode_sha256"], (b["vmlinuz_sha256"], *initrd))
            if cause:
                problems.append(f"{image} {b['kernel_version']}: {why}")
    return problems


# D-115: TGOS builds its own initramfs (image/build/build-initramfs.sh), so the initramfs of a build is known only once it
# is built. The image's own copy of the list gets it, named for the build, so that local status's K-10 knows the file the
# PC measures; a remote verifier learns it only at release step 4 (docs/build-and-test.md "Publishing a version"), read
# from the published image. The kernel must still be one that the repository names for the image, in the list or, for a base
# whose kernel no version of TGOS has had yet, among the kernels of the pinned bases (D-572, load_base_kernels): an image with any
# other kernel gets no entry and stops at check_image_root (image/build/build.sh section 8b). So does an image whose kernel no
# entry holds any more and no name names: a kernel that only developer builds have had is refused by taking its name out.
BUILD_RELEASE_PREFIX = "image build "


def own_initramfs_entries(root: Path, image: str, reference: BootFilesList, base: str, build: str,
                          base_kernels: Sequence[BaseKernel] = ()) -> list[dict]:
    """Entries for the image's own copy of the list: one for each kernel of the image at `root` that `reference` holds for
    `image` (same version, file and Authenticode digests; not withdrawn anywhere) but not with this initramfs, or that
    `base_kernels` names for `image` with the same three values and the file's size (BaseKernel.is_kernel_of). Each is the
    kernel's values with the image's initramfs, and its only release name is BUILD_RELEASE_PREFIX + `build`, which no version
    number has, so the entry can never count as a release (tests/test_own_initramfs.py). A kernel that an entry of `reference`
    withdraws, by any of its three names, gets none, wherever it is named. ValueError when the initramfs cannot be read (D-331
    `records_state`): the build then stops."""
    out = []
    for b in image_boot_files(root):
        kernel = [e for e in reference.entries if e.image == image and e.kernel_version == b["kernel_version"]
                  and e.vmlinuz_sha256 == b["vmlinuz_sha256"]
                  and e.vmlinuz_authenticode_sha256 == b["vmlinuz_authenticode_sha256"]]
        initrd = tuple(f["sha256"] for f in b["initrd"])
        names = {b["vmlinuz_authenticode_sha256"], b["vmlinuz_sha256"], b["kernel_version"]}
        withdrawn = (reference.withdrawal(b["vmlinuz_authenticode_sha256"])[0] or any(n in reference.refused for n in names)
                     or any(e.withdrawn and names & {e.vmlinuz_authenticode_sha256, e.vmlinuz_sha256, e.kernel_version} for e in reference.entries))
        if (not (kernel or any(k.is_kernel_of(image, b) for k in base_kernels)) or withdrawn
                or any(e.initrd_sha256 == initrd for e in kernel)):
            continue
        out.append({"image": image, "kernel_version": b["kernel_version"], "base": base,
                    "vmlinuz_sha256": b["vmlinuz_sha256"], "vmlinuz_authenticode_sha256": b["vmlinuz_authenticode_sha256"],
                    "vmlinuz_size": b["vmlinuz_size"], "initrd": b["initrd"],
                    "releases": [(BUILD_RELEASE_PREFIX + build)[:64]], "published_images": [], "withdrawn": "",
                    "records_state": initramfs.file_records_state(Path(root) / "usr/lib/modules" / b["kernel_version"] / "initramfs.img")})
    return out
