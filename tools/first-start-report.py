#!/usr/bin/python3
"""A read-only report of a PC's first start of a new TGOS version, ready to commit as evidence (roadmap tasks 2 and 3; E-225).

usage: sudo python3 -I tools/first-start-report.py [--ek-template] [OUTDIR]

Run it once after the login, in the start that should be checked. OUTDIR must not exist yet, or be an empty folder that is not a
symbolic link; the default is first-start-<version>-<UTC date> in the current folder. It gets report.md, a table of the checks
below with PASS, FAIL, NOT SEEN or INFO and what was seen, and raw/ with what each check read. The heading says PHYSICAL or VIRTUAL
from systemd-detect-virt, and "level unknown" when that does not answer.

  version       which version runs, which one is the other boot entry, and which one is loaded (rpm-ostree status --json); a change
                of version is the running version, as the default entry, after an older one. Local rpm-ostree changes are counted,
                never named (they are a private setup).
  first start   the previous start of Linux ran another kernel and initramfs (the ostree= path of its kernel command line, in the
                journal), so this is the first start of the running deployment
  status        tgos-status.service's own run at this start (its first run in this start's journal): the verdict of the snapshot
                it wrote and what it waited for; later runs (the dashboard's Refresh) are only counted. /run/tgos/status.json,
                which the dashboard reads, is named.
  warning       no CryptographyDeprecationWarning from Python in this start's journal (KI-02)
  status-now    sudo tgos status --json now: exit code 0 and the verdict met
  gpu           per AMD display device that amdgpu drives, the line of TGOS's rule (journalctl -k -t tgos-gpu-runtime-pm):
                "switched off for this boot" with power/control "on" passes, "unchanged" is not needed there, the warning of a
                card that already powered down fails, no line is not seen; amdgpu.runpm=0 on the kernel command line fails (KI-80,
                E-148); amdgpu.ppfeaturemask is named
  greenboot     greenboot's health check of this start passed, the unit succeeded, it saw no fallback, and GRUB's environment
                says boot_success=1 without a count, or that TGOS already counts the next starts (tgos_counted=running:...; since D-176
                it does so right after the check); only greenboot's, GRUB's and TGOS's own variables of /boot/grub2/grubenv
                are reported, and whether /boot/grub2/grub.cfg has greenboot's counting lines (KI-10, KI-115, KI-116)
  boot-entries  the mode on the command line, and tgos bootentries status --json: block up to date, the key file current
  event-log     the size of the firmware's event log against the log area that the firmware announces (LAML in the ACPI TPM2
                table, a minimum): a longer log fails only when MB-1 of tgos status (the log replays to the TPM's PCRs) fails too
  tpm           tpm2_getcap properties-fixed, and the EK certificate's issuer (the certificate is never stored, nor its serial)
  ek-template   only with --ek-template (D-123, E-228): the fields of the template of the RSA endorsement key that TGOS's agent
                makes, and whether check_endorsement_key accepts it as the TCG template L-1; never the key itself (below)
  system        the number of failed units (only units of the image are named: other names can carry disk ids and folder
                names), systemd-analyze time, the clock chip's setting in /etc/adjtime, the daily update's timer, the
                installer's clock log

Without --ek-template it only reads, and writes nothing outside OUTDIR. Of the commands in READ_ONLY below, rpm-ostree may start its own daemon through
D-Bus, which stops by itself when idle; nothing else is started or stopped. The TPM gets TPM2_PCR_Read (through the kernel, for
tgos status), TPM2_GetCapability, TPM2_NV_ReadPublic and TPM2_NV_Read of the EK certificate's index (with the index's own empty
password, and only when the index is exempt from the dictionary-attack counter: src/tgos/status/ekroca.py), always through the
kernel's resource manager /dev/tpmrm0; no object, session or handle is created, and nothing is attested: task 3's attestation is a
separate step. GRUB's environment is read as a file.

With --ek-template it does more, once, at the end and only when OUTDIR is usable: if tpm2_getcap properties-variable
(TPM2_GetCapability) shows that the endorsement hierarchy is switched on and has no password and that the TPM is not in lockout,
it runs the agent's own tpm2_createek -G rsa (EK_CREATE below, which is what the agent runs at every attestation). In tpm2-tools
5.8 the TPM then gets three TPM2_GetCapability of its algorithms and three TPM2_StartAuthSession, one HMAC session each for the
owner hierarchy, the endorsement hierarchy and the key, none with a password; TPM2_CreatePrimary in the endorsement hierarchy,
authorized through the endorsement hierarchy's session with its empty password; TPM2_ContextSave of the key; and TPM2_FlushContext
of the key (-R) and of the three sessions. The kernel's resource manager adds its own TPM2_ContextSave, TPM2_ContextLoad and
TPM2_FlushContext around each command, and flushes whatever the connection leaves when it closes. So the key and the sessions are
transient, nothing gets a persistent handle, nothing in the TPM's NV memory is read or written, and the TPM makes the same key
from its endorsement seed each time (sources in evidence/fixes/first-start-ek-template/sources). tpm2_createek writes ek.pub and
ek.ctx into a new, empty temporary folder that only root can read; it is deleted afterward, also when the report is stopped
with Ctrl+C, SIGTERM or SIGHUP during the call. Of the key only the template is reported: type, nameAlg, objectAttributes,
authPolicy, symmetric, scheme, keyBits, the exponent as written, the area's length, the modulus's length in bits and
check_endorsement_key's answer, and, when tpm2_createek fails, the first line of its error output. The modulus, ek.pub, ek.ctx,
tpm2_createek's standard output and the key's Name (or any other digest of it) identify the TPM and are never written.

Only text read from the PC is changed before it is written: the PC's network names and user names (from /etc/passwd, three letters
or longer), their home folders, UUIDs (disk and partition ids, the boot id), MAC addresses, disk ids, e-mail addresses,
certificates and the TPM's reset count. Then every file is searched with the kinds of CONTRIBUTING.md rule 4's pattern and for the names;
a hit names the file and line, never the text, and the report then says that the folder is NOT ready to commit. The folder is made
by this program and belongs to the person who ran sudo (SUDO_UID); only they can read it.

Exit status: 0 every check PASS or INFO; 1 a check FAIL or NOT SEEN; 2 not root, OUTDIR not usable, or the report not written
whole; 3 the search found something.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

PASS, FAIL, NOT_SEEN, INFO = "PASS", "FAIL", "NOT SEEN", "INFO"
TGOS = "/usr/bin/tgos"
READ_ONLY = (
    ("rpm-ostree", "status", "--json"),
    ("systemd-detect-virt",),
    ("journalctl", "-b", "-1", "-k", "-o", "cat", "--no-pager"),
    ("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager"),
    ("journalctl", "-b", "-o", "cat", "--no-pager"),
    (TGOS, "status", "--json"),
    ("journalctl", "-b", "-k", "-t", "tgos-gpu-runtime-pm", "-o", "cat", "--no-pager"),
    ("systemctl", "show", "greenboot-healthcheck.service", "--property=Result,ActiveState,ExecMainStatus"),
    ("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager"),
    (TGOS, "bootentries", "status", "--json"),
    ("tpm2_getcap", "-T", "device:/dev/tpmrm0", "properties-fixed"),
    ("systemd-analyze", "time"),
    ("systemctl", "--failed", "--plain", "--no-legend", "--no-pager"),
    ("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState"),
)
# --ek-template only (D-123, E-228). EK_CREATE is the agent's own call (src/tgos/agent/agent.py, prepare_keys) through the kernel's
# resource manager, with -R, which flushes the key in tpm2_createek itself. "ek.ctx" is no number, so tpm2_createek saves a context
# file and never makes the key persistent. Without -t it takes its own template for "rsa", not one from the TPM's NV indices: what
# the agent gets. Without -z its empty passwords become HMAC sessions, as the agent's do (tpm2-tools 5.8: tools/tpm2_createek.c,
# lib/tpm2_auth_util.c; evidence/fixes/first-start-ek-template/sources).
EK_STATE = ("tpm2_getcap", "-T", "device:/dev/tpmrm0", "properties-variable")
EK_CREATE = ("tpm2_createek", "-T", "device:/dev/tpmrm0", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub", "-R")
ALG_NAMES = {0x0001: "rsa", 0x0004: "sha1", 0x0006: "aes", 0x000B: "sha256", 0x000C: "sha384", 0x000D: "sha512", 0x0010: "null",
             0x0014: "rsassa", 0x0015: "rsaes", 0x0016: "rsapss", 0x0017: "oaep", 0x0023: "ecc", 0x0043: "cfb"}
# GRUB's environment: only these variables are reported (a grubenv can hold kernelopts with the root file system's UUID)
GRUB_VARS = ("boot_success", "boot_counter", "boot_indeterminate", "fallback", "greenboot_next_deployment_id", "tgos_counted",
             "tgos_left", "saved_entry", "next_entry", "menu_auto_hide")
INSTALLED = Path("/usr/lib/tgos/src")                # the installed version's Python package
GENERIC_HOSTS = {"localhost", "localhost.localdomain", "bazzite", "fedora", "tgos", "lab-pc"}   # the default names say nothing
# failed units that are named in the report: the image's own; any other name can carry a disk id or a folder's name (review F1)
IMAGE_UNITS = re.compile(r"^(tgos-|greenboot|uupd|rpm-ostree|bootc-|ostree-|plymouth|tpm2|sddm|NetworkManager)[A-Za-z0-9_.-]*$")
TGOS_VERSION = re.compile(r"-tgos\.(\d+)\.(\d+)\.(\d+)$")
VERDICT_LINE = re.compile(r"EAC v2 local verdict (\S+?)(?:;|$)")
WARNING = re.compile(r":\d+: CryptographyDeprecationWarning: ")          # Python's form: <file>:<line>: <category>: <text>
COMMAND_LINE = re.compile(r"^(?:Kernel )?[Cc]ommand line: (.*)$")
# The kinds of CONTRIBUTING.md rule 4's pattern: home folders, e-mail addresses, MAC addresses, disk ids (as whole words here, so that "data-" is
# not one, and also in systemd's escaped form) and certificates
PRIVATE = re.compile(r"/home/|/var/home|@[a-z0-9.-]+\.(com|org|net)|([0-9a-f]{2}:){5}|(?<![A-Za-z0-9])(ata|wwn)(-|\\x2d)|BEGIN CERTIFICATE",
                     re.I)


def _src() -> str:
    """The installed tgos package (the version that runs), else the repository's own."""
    for p in (INSTALLED, Path(__file__).resolve().parent.parent / "src"):
        if (p / "tgos" / "__init__.py").is_file():
            return str(p)
    return ""


def run_command(argv: tuple[str, ...], cwd: str | None = None) -> tuple[int | None, str, str]:
    """(exit code, stdout, stderr); None and the error when the program is missing or does not end within two minutes."""
    try:
        p = subprocess.run(list(argv), capture_output=True, text=True, errors="replace", timeout=120, stdin=subprocess.DEVNULL,
                           cwd=cwd)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "", f"{exc.__class__.__name__}: {exc}"
    return p.returncode, p.stdout, p.stderr


def _use_tgos() -> None:
    src = _src()
    if not src:
        raise FileNotFoundError("TGOS's Python package is neither installed nor next to this tool")
    if src not in sys.path:
        sys.path.insert(0, src)


def read_ek_certificate() -> bytes:
    _use_tgos()
    from tgos.status import ekroca, tpminfo                 # noqa: PLC0415 - only on the PC, as root
    return ekroca.read_certificate(tpminfo.send_linux)


def known_certificate(raw: bytes) -> tuple:
    """The certificate at the start of what the TPM holds, read as TGOS's agent and verifier read it (D-465, D-468), and which known
    defect it has."""
    _use_tgos()
    from tgos.agent import agent                            # noqa: PLC0415 - needs python3-cryptography, which is in the image
    from tgos.tpm import ekcert                             # noqa: PLC0415
    der = agent._first_der(raw)
    if der is None:
        raise ValueError("no certificate stands there")
    cert, _, defect = ekcert._load_leaf(der)
    return cert, defect


def _stop(signum, _frame):
    raise SystemExit(128 + signum)


def create_ek_area() -> tuple[int | None, bytes | None, str]:
    """EK_CREATE in a new, empty temporary folder that only root can read, deleted afterward with ek.pub and ek.ctx: (exit code, the
    TPM2B_PUBLIC that tpm2_createek wrote, its stderr). Its stdout is dropped unread. SIGTERM and SIGHUP (a closed terminal) end the
    call like Ctrl+C does, through an exception, so that the folder is deleted then too (review F5)."""
    old = {sig: signal.signal(sig, _stop) for sig in (signal.SIGTERM, signal.SIGHUP)}
    try:
        with tempfile.TemporaryDirectory(prefix="tgos-ek-template-") as d:
            rc, _, err = run_command(EK_CREATE, cwd=d)
            try:
                area = (Path(d) / "ek.pub").read_bytes() if rc == 0 else None
            except OSError:
                area = None
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)
    return rc, area, err


def ek_checker() -> tuple[str, object]:
    """src/tgos/tpm/structures.py with check_endorsement_key (D-123): this checkout's (the verifier's newest), else the installed
    version's (0.1.8 has none). Loaded from its file under a name of its own, so that it never mixes with the tgos package that
    read_ek_certificate imports."""
    places = (("this checkout's", Path(__file__).resolve().parent.parent / "src"), ("the installed", INSTALLED))
    for i, (where, base) in enumerate(places):
        path, name = base / "tgos" / "tpm" / "structures.py", f"tgos_ek_structures_{i}"
        spec = importlib.util.spec_from_file_location(name, path) if path.is_file() else None
        if spec is None:
            continue
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod                             # dataclasses look their module up there
        try:
            spec.loader.exec_module(mod)
        except Exception:                                   # noqa: BLE001 - try the next one
            sys.modules.pop(name, None)
            continue
        if hasattr(mod, "check_endorsement_key") and hasattr(mod, "parse_public"):
            return f"{where} src/tgos/tpm/structures.py", mod
    return "", None


@dataclass
class PC:
    """What the report reads: files under `root`, the commands of READ_ONLY (and EK_STATE) through `run`, the EK certificate
    through `ek`; with --ek-template the key's public area through `ek_area` and the check from `checker`."""
    root: Path = Path("/")
    run: object = run_command
    ek: object = read_ek_certificate
    ek_area: object = create_ek_area
    checker: object = ek_checker
    commands: list = field(default_factory=list)

    def sh(self, *argv: str) -> tuple[int | None, str, str]:
        if argv not in READ_ONLY + (EK_STATE,):
            raise AssertionError(f"not a read-only command of this report: {argv}")
        self.commands.append(argv)
        return self.run(argv)

    def path(self, p: str) -> Path:
        return self.root / p.lstrip("/")

    def text(self, p: str) -> str | None:
        try:
            return self.path(p).read_text(errors="replace")
        except OSError:
            return None

    def data(self, p: str) -> bytes | None:
        try:
            return self.path(p).read_bytes()
        except OSError:
            return None


@dataclass
class Check:
    name: str
    state: str
    seen: str
    raw: dict = field(default_factory=dict)      # file name in raw/ -> text


# --- what the PC is called: replaced in what is read before anything is written ------------------------------------------------------
def names(pc: PC) -> list[str]:
    """The PC's network names and its people's user names, three letters or longer: shorter ones say nothing and would rewrite
    ordinary words (review F12)."""
    found = set()
    for p in ("/etc/hostname", "/proc/sys/kernel/hostname"):
        found.add((pc.text(p) or "").strip())
    if pc.root == Path("/"):
        found.add(socket.gethostname())
    found = {h.split(".")[0] for h in found if h} | found
    hosts = {h for h in found if h and h.lower() not in GENERIC_HOSTS}
    users = set()
    for line in (pc.text("/etc/passwd") or "").splitlines():
        f = line.split(":")
        if len(f) >= 6 and f[2].isdigit() and 1000 <= int(f[2]) < 60000:
            users.add(f[0])
            users.add(Path(f[5]).name)
    if os.environ.get("SUDO_USER") and pc.root == Path("/"):
        users.add(os.environ["SUDO_USER"])
    return sorted({n for n in hosts | users if len(n) >= 3 and n not in ("root", "user")}, key=len, reverse=True)


def scrubber(found: list[str]):
    word = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])", re.I) for n in found]
    subs = [
        (re.compile(r"\\x2d"), "-"),                    # systemd's escaped "-" in unit names (review F1), so that the rules below see it
        (re.compile(r"-----BEGIN [A-Z ]+-----.*?-----END [A-Z ]+-----", re.S), "<certificate removed>"),
        (re.compile(r"-----BEGIN [A-Z ]+-----"), "<certificate removed>"),
        (re.compile(r"(/var)?/home/[^/\s\"']+"), "<home>"),
        (re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"), "<uuid>"),
        (re.compile(r"(?<![0-9A-Fa-f:])([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])"), "<mac>"),
        (re.compile(r"\b(?:(?:ata|nvme|usb|scsi|mmc)-[A-Za-z0-9]+[_.-][^\s\"',]*|wwn-0x[0-9A-Fa-f]+)"), "<disk id>"),
        (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<e-mail>"),
        (re.compile(r"(\"reset_count\":\s*)\"?\d+\"?"), r'\1"(cut)"'),     # a long-lived count of this TPM (review F9)
    ]

    def scrub(text: str) -> str:
        for rx, new in subs:
            text = rx.sub(new, text)
        for rx in word:
            text = rx.sub("user", text)
        return text
    return scrub


def search(files: dict[str, str], found: list[str]) -> list[str]:
    """Every place in the files that still looks private: 'file:line', never the text."""
    word = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])", re.I) for n in found]
    hits = []
    for name in sorted(files):
        for i, line in enumerate(files[name].splitlines(), 1):
            if PRIVATE.search(line) or any(rx.search(line) for rx in word):
                hits.append(f"{name}:{i}")
    return hits


# --- the checks ---------------------------------------------------------------------------------------------------------------------
def short(d: dict | None) -> str:
    if not d:
        return "none"
    digest = str(d.get("container-image-reference-digest") or "")
    v = str(d.get("version") or "an unknown version")
    return f"{v} ({digest[:19] + '...' if digest.startswith('sha256:') else 'no digest'})"


def tgos_version(d: dict | None) -> tuple[int, int, int] | None:
    m = TGOS_VERSION.search(str((d or {}).get("version") or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def pre_release(d: dict | None) -> bool:
    """A developer build: it has the number of the version it leads up to (D-425)."""
    return "-dev" in str((d or {}).get("container-image-reference") or "").rpartition("/")[2]


def check_version(pc: PC) -> tuple[Check, dict]:
    rc, out, err = pc.sh("rpm-ostree", "status", "--json")
    try:
        deps = json.loads(out)["deployments"]
    except (ValueError, KeyError, TypeError):
        return Check("A new version started", NOT_SEEN, f"rpm-ostree status --json gave no deployments (exit {rc}; {err.strip()[:200]})",
                     {"rpm-ostree-status.txt": f"exit {rc}\n{err}"}), {}
    entries = [d for d in deps if d.get("staged") is not True]
    staged = next((d for d in deps if d.get("staged") is True), None)
    booted = next((d for d in entries if d.get("booted") is True), None)
    other = next((d for d in entries if d is not booted), None)
    lines = []
    for d in deps:
        role = "loaded for the next start" if d.get("staged") is True else ("running" if d is booted else "other entry")
        changes = {k: len(d.get(k) or []) for k in ("requested-packages", "requested-local-packages", "requested-base-removals",
                                                     "requested-base-local-replacements")}
        lines.append(f"{role}: {short(d)}, {d.get('container-image-reference') or 'no image address'}, pinned {d.get('pinned') is True}, "
                     "local rpm-ostree changes (counted, not named): "
                     + ", ".join(f"{k.removeprefix('requested-')} {n}" for k, n in changes.items()))
    raw = {"versions.txt": "\n".join(lines) + "\n"}
    info = {"booted": booted, "other": other, "staged": staged}
    if booted is None:
        return Check("A new version started", NOT_SEEN, "rpm-ostree names no running deployment", raw), info
    seen = f"running {short(booted)}; other entry {short(other)}; loaded {short(staged)}"
    if entries.index(booted) != 0:
        return Check("A new version started", FAIL, seen + ". The running version is not the default entry: GRUB's fallback, or a "
                     "choice in the boot menu", raw), info
    now, before = tgos_version(booted), tgos_version(other)
    if now and before and (now > before or now == before and pre_release(other) and not pre_release(booted)):
        return Check("A new version started", PASS, seen, raw), info
    return Check("A new version started", NOT_SEEN, seen + ". No change to a newer TGOS version is seen in the boot entries", raw), info


def boot_files(cmdline: str) -> str:
    """The checksum of kernel and initramfs in an ostree= path (/ostree/boot.N/<os>/<checksum>/<serial>): which deployment's files
    started."""
    arg = next((t.partition("=")[2] for t in cmdline.split() if t.startswith("ostree=")), "")
    parts = arg.strip("/").split("/")
    return parts[3] if len(parts) >= 5 and parts[0] == "ostree" else ""


def check_first_start(pc: PC, cmdline: str) -> Check:
    name = "First start of this version"
    now = boot_files(cmdline)
    rc, out, err = pc.sh("journalctl", "-b", "-1", "-k", "-o", "cat", "--no-pager")
    before_line = next((m.group(1) for m in map(COMMAND_LINE.match, out.splitlines()) if m), None)
    if not now:
        return Check(name, NOT_SEEN, "the kernel command line has no ostree= path")
    if before_line is None:
        return Check(name, NOT_SEEN, f"the journal has no earlier start of Linux with its command line (exit {rc}; "
                     f"{(err.strip().splitlines() or [''])[0][:200]})")
    before = boot_files(before_line)
    seen = f"kernel and initramfs of this start {now[:12]}..., of the previous start of Linux {before[:12] + '...' if before else 'unknown'}"
    if before and before != now:
        return Check(name, PASS, seen + ": the previous start ran another deployment")
    return Check(name, NOT_SEEN, seen + ": not shown that this is the first start of the running deployment")


def _journal_runs(out: str) -> list[list[tuple[float, str]]]:
    """A unit's journal (-o json) split into its runs, by systemd's invocation id, in the order the runs began. Lines without an id
    count as one run only when no line has one."""
    runs: dict[str, list[tuple[float, str]]] = {}
    for row in out.splitlines():
        try:
            e = json.loads(row)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        msg = e.get("MESSAGE", "")
        if isinstance(msg, list):                       # journalctl gives a message that is not UTF-8 as a list of bytes
            msg = bytes(b for b in msg if isinstance(b, int) and 0 <= b < 256).decode(errors="replace")
        try:
            mono = int(e.get("__MONOTONIC_TIMESTAMP", "0")) / 1e6
        except (TypeError, ValueError):
            mono = 0.0
        run = str(e.get("_SYSTEMD_INVOCATION_ID") or e.get("INVOCATION_ID") or "")
        runs.setdefault(run, []).append((mono, str(msg or "")))
    with_id = [lines for run, lines in runs.items() if run]
    return with_id or list(runs.values())


def _trim(status: dict) -> dict:
    """A status without the saved attestation (its subject names the TPM)."""
    status = dict(status)
    att = status.pop("last_attestation", None)
    status.pop("last_attestation_check", None)
    status["last_attestation"] = "left out by tools/first-start-report.py" if att else None
    return status


def check_status_at_start(pc: PC) -> Check:
    name = "Status check during the start (tgos-status.service)"
    rc, out, err = pc.sh("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager")
    runs = _journal_runs(out)
    journal = "".join(f"run {i + 1}: {t:10.3f} s  {m}\n" for i, r in enumerate(runs) for t, m in r) or \
        f"(no lines; journalctl exit {rc}; {err.strip()[:200]})\n"
    raw = {"tgos-status-journal.txt": journal}
    boot_id = (pc.text("/proc/sys/kernel/random/boot_id") or "").strip()
    try:
        snap = json.loads(pc.text("/run/tgos/status.json") or "")
        meta = snap.get("meta") or {}
        raw["status-file.json"] = json.dumps(_trim(snap), indent=2) + "\n"
        after = (meta.get("generated_at") or 0) - (meta.get("boot_time") or 0)
        file_text = (f"the dashboard's file /run/tgos/status.json: verdict {(snap.get('verdict') or {}).get('state')}, "
                     + (f"taken {after} s after the start" if meta.get("boot_id") == boot_id and boot_id else "NOT of this start"))
    except (ValueError, AttributeError, TypeError):
        file_text = "the dashboard's file /run/tgos/status.json is missing or unreadable"
    if not runs:
        return Check(name, NOT_SEEN, f"no run of the unit in this start's journal; {file_text}", raw)
    first, later = runs[0], len(runs) - 1
    wrote = next(((t, m) for t, m in first if m.startswith("wrote ") and VERDICT_LINE.search(m)), None)
    waited = next((m for _, m in first if m.startswith(("waited ", "did not wait "))), None)
    refreshed = f"; {later} later run{'s' if later != 1 else ''} (Refresh) not judged" if later else ""
    if wrote is None:
        return Check(name, FAIL, f"the unit's first run at {first[0][0]:.1f} s wrote no snapshot{refreshed}; {file_text}", raw)
    verdict = VERDICT_LINE.search(wrote[1]).group(1)
    seen = (f"first run's snapshot at {wrote[0]:.1f} s: verdict {verdict}; " + (f"it {waited[:300]}" if waited else "it waited for nothing")
            + f"{refreshed}; {file_text}")
    return Check(name, PASS if verdict == "met" else FAIL, seen, raw)


def check_warning(pc: PC) -> Check:
    name = "No CryptographyDeprecationWarning in this start (KI-02)"
    rc, out, err = pc.sh("journalctl", "-b", "-o", "cat", "--no-pager")
    if rc is None or (rc != 0 and not out):
        return Check(name, NOT_SEEN, f"journalctl failed: {err.strip()[:200]}")
    lines = out.splitlines()
    if not lines:
        return Check(name, NOT_SEEN, "this start's journal has no lines")
    hits = [ln for ln in lines if WARNING.search(ln)]
    if hits:
        return Check(name, FAIL, f"{len(hits)} of {len(lines)} lines of this start's journal",
                     {"cryptography-warning.txt": "\n".join(hits[:20]) + "\n"})
    return Check(name, PASS, f"none in {len(lines)} lines of this start's journal")


def check_status_now(pc: PC) -> tuple[Check, dict]:
    rc, out, err = pc.sh(TGOS, "status", "--json")
    try:
        status = json.loads(out)
        state = (status.get("verdict") or {}).get("state")
    except (ValueError, AttributeError):
        return Check("sudo tgos status now", NOT_SEEN, f"no JSON (exit {rc}; {err.strip()[:200]})",
                     {"tgos-status-now.txt": f"exit {rc}\n{out}\n{err}"}), {}
    failing = [f"{c.get('id')} {c.get('status')}" for c in status.get("checks") or [] if c.get("status") not in ("pass", "n/a")]
    raw = {"tgos-status-now.json": json.dumps(_trim(status), indent=2) + "\n"}
    seen = f"exit {rc}, verdict {state}" + (f"; not pass: {', '.join(failing)}" if failing else "; every check pass or n/a")
    return Check("sudo tgos status now", PASS if rc == 0 and state == "met" else FAIL, seen, raw), status


def amd_display_devices(pc: PC) -> list[tuple[str, str, str, str]]:
    """(slot, driver, power/control, power/runtime_status) of each AMD display device."""
    found = []
    base = pc.path("/sys/bus/pci/devices")
    for dev in sorted(base.iterdir()) if base.is_dir() else []:
        rd = lambda n: (pc.text(f"/sys/bus/pci/devices/{dev.name}/{n}") or "").strip()   # noqa: E731
        if rd("vendor").lower() == "0x1002" and rd("class").lower().startswith("0x03"):
            try:
                driver = os.path.basename(os.readlink(dev / "driver"))
            except OSError:
                driver = "none"
            found.append((dev.name, driver, rd("power/control") or "unreadable", rd("power/runtime_status") or "unreadable"))
    return found


def check_gpu(pc: PC, cmdline: list[str]) -> Check:
    name = "Graphics card kept powered (KI-80)"
    rc, out, err = pc.sh("journalctl", "-b", "-k", "-t", "tgos-gpu-runtime-pm", "-o", "cat", "--no-pager")
    said = [ln.strip() for ln in out.splitlines() if ln.strip()]
    devices = amd_display_devices(pc)
    runpm0 = "amdgpu.runpm=0" in cmdline
    mask = [t for t in cmdline if t.startswith("amdgpu.ppfeaturemask=")]
    raw = {"gpu.txt": "journalctl -k -t tgos-gpu-runtime-pm (this start):\n" + ("".join(f"  {ln}\n" for ln in said) or "  (no lines)\n")
           + "AMD display devices (slot, driver, power/control, power/runtime_status):\n"
           + ("".join(f"  {s} {d} {c} {r}\n" for s, d, c, r in devices) or "  (none)\n")
           + f"amdgpu.runpm=0 on the command line: {runpm0}\namdgpu.ppfeaturemask on it: {', '.join(mask) or 'no'}\n"}
    if not devices:
        return Check(name, NOT_SEEN, "no AMD display device", raw)
    states, words = [], []
    for slot, driver, control, _ in devices:
        mine = [ln for ln in said if ln.startswith(f"{slot}: ")]
        if driver != "amdgpu" and not mine:                           # the rule runs only for cards that amdgpu drives
            states.append(INFO)
            words.append(f"{slot}: driven by {driver}, not amdgpu: the rule does not run for it")
        elif any("runtime power management switched off for this boot" in ln for ln in mine):
            states.append(PASS if control == "on" else FAIL)
            words.append(f"{slot}: switched off for this boot, power/control {control}")
        elif any("already '" in ln for ln in mine):                     # the rule's warning: the card powered down before it could run
            states.append(FAIL)
            words.append(f"{slot}: the rule came too late, the card had powered down already")
        elif any("runtime power management unchanged" in ln for ln in mine):
            states.append(INFO)
            words.append(f"{slot}: not needed here ({mine[0].partition('unchanged: ')[2][:120]})")
        else:
            states.append(NOT_SEEN)
            words.append(f"{slot}: no line of the rule, power/control {control}")
    seen = ("; ".join(words) + f"; amdgpu.runpm=0 {'IS' if runpm0 else 'is not'} on the command line; "
            + (f"{mask[0]} kept" if mask else "no amdgpu.ppfeaturemask"))
    # a card the rule said nothing about is not shown to be kept powered, even when another card is
    state = FAIL if runpm0 or FAIL in states else NOT_SEEN if NOT_SEEN in states else PASS if PASS in states else INFO
    return Check(name, state, seen, raw)


def grub_env(data: bytes | None) -> dict[str, str] | None:
    """GRUB's environment block ('key=value' lines after '# GRUB Environment Block', padded with '#'), read as a file:
    grub2-editenv would create a missing one (review F6)."""
    if data is None:
        return None
    env = {}
    for line in data[:65536].decode(errors="replace").splitlines():
        k, sep, v = line.partition("=")
        if sep and not line.startswith("#"):
            env[k] = v
    return env


def check_greenboot(pc: PC) -> Check:
    name = "greenboot's health check of this start"
    _, show, _ = pc.sh("systemctl", "show", "greenboot-healthcheck.service", "--property=Result,ActiveState,ExecMainStatus")
    _, out, _ = pc.sh("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager")
    unit = dict(ln.partition("=")[::2] for ln in show.splitlines() if "=" in ln)
    all_env = grub_env(pc.data("/boot/grub2/grubenv"))
    env = {k: v for k, v in (all_env or {}).items() if k in GRUB_VARS}
    cfg = pc.text("/boot/grub2/grub.cfg")
    if cfg is None:
        cfg_text = "/boot/grub2/grub.cfg could not be read"
    else:
        counting = sum(1 for ln in cfg.splitlines() if "boot_counter" in ln)
        glued = "save_env boot_success###" in cfg
        cfg_text = (f"/boot/grub2/grub.cfg: {counting} lines with boot_counter (greenboot's counting), "
                    + ("the glued line 'save_env boot_success### END ...' of greenboot 0.16.5 and older (E-177 fact 2)" if glued
                       else "no glued 'save_env boot_success###' line"))
    lines = [ln for ln in out.splitlines() if ln.strip()]
    passed = any("health-check passed" in ln.lower() for ln in lines)
    # greenboot 0.16.x: "GRUB kernel fallback detected" and "FALLBACK BOOT DETECTED! ..."; "disarming GRUB fallback" is a good start's line
    # On a PC with changes of its own and a third version TGOS goes back in greenboot's place, and greenboot says nothing (D-430)
    fallback = [ln for ln in lines if "fallback" in ln.lower() and "detected" in ln.lower() or "TGOS goes back here in greenboot's place" in ln]
    raw = {"greenboot.txt": f"systemctl show greenboot-healthcheck.service:\n{show}\njournal of this start:\n{out}\n"
           + "GRUB's environment (greenboot's, GRUB's and TGOS's variables only):\n"
           + ("".join(f"  {k}={v}\n" for k, v in env.items()) or ("  (none of them)\n" if all_env is not None else
                                                                  "  (/boot/grub2/grubenv could not be read)\n"))
           + cfg_text + "\n"}
    seen = (("passed" if passed else "no 'health-check passed' line") + ("; " + fallback[0].strip()[:200] if fallback else "")
            + f"; unit Result={unit.get('Result', '?')} ActiveState={unit.get('ActiveState', '?')}"
            + "; GRUB's environment: " + (", ".join(f"{k}={v}" for k, v in env.items()) or "none of those variables") + f"; {cfg_text}")
    if unit.get("ActiveState") in ("activating", "reloading"):
        return Check(name, NOT_SEEN, "the health check still runs: run the report again later; " + seen, raw)
    if not lines:
        return Check(name, NOT_SEEN, "no journal lines of greenboot's health check in this start; " + seen, raw)
    ended = env.get("boot_success") == "1" and env.get("boot_counter", "") == ""        # greenboot's own state after a passing check
    next_ones = (env.get("tgos_counted", "").startswith("running:") and env.get("boot_success") == "0"     # ... and TGOS's after it (D-176)
                 and env.get("boot_counter", "").isdigit() and int(env["boot_counter"]) > 0)
    ok = (passed and not fallback and unit.get("Result") == "success" and unit.get("ActiveState") == "active" and (ended or next_ones))
    return Check(name, PASS if ok else FAIL, seen, raw)


def check_boot_entries(pc: PC, cmdline: list[str]) -> Check:
    mode = next((t.partition("=")[2] for t in reversed(cmdline) if t.startswith("tgos.mode=")), "not on the command line")
    rc, out, err = pc.sh(TGOS, "bootentries", "status", "--json")
    try:
        st = json.loads(out)
    except ValueError:
        return Check("Boot entries and key file", NOT_SEEN, f"mode {mode}; tgos bootentries status gave no JSON (exit {rc}; "
                     f"{err.strip()[:200]})")
    key = (st.get("key_file") or {}).get("state")
    seen = (f"mode {mode}; General block up to date: {st.get('up_to_date')}; key entry: {st.get('key_entry')}; key file: {key}; "
            f"exit {rc}" + (f"; errors: {'; '.join(st.get('errors') or [])[:300]}" if st.get("errors") else ""))
    ok = rc == 0 and st.get("up_to_date") is True and key == "current"
    return Check("Boot entries and key file", PASS if ok else FAIL, seen, {"bootentries.json": json.dumps(st, indent=2) + "\n"})


def laml(table: bytes | None) -> tuple[int, int] | None:
    """(LAML, LASA) of an ACPI TPM2 table: after the 36-byte header, platform class, reserved, control area and start method (52 bytes),
    12 bytes of start-method parameters, then LAML (4 bytes) and LASA (8 bytes): TCG ACPI Specification, the TPM2 table; Linux's
    drivers/char/tpm/eventlog/acpi.c reads them the same way, and takes a 0 in either for no log area. None for a table without
    them."""
    if not table or len(table) < 76 or table[:4] != b"TPM2" or struct.unpack_from("<I", table, 4)[0] < 76:
        return None
    area = struct.unpack_from("<I", table, 64)[0], struct.unpack_from("<Q", table, 68)[0]
    return area if all(area) else None


def check_event_log(pc: PC, status: dict) -> Check:
    name = "Event log fits the firmware's log area"
    log = pc.data("/sys/kernel/security/tpm0/binary_bios_measurements")
    area = laml(pc.data("/sys/firmware/acpi/tables/TPM2"))
    if log is None:
        return Check(name, NOT_SEEN, "the event log could not be read")
    if area is None:
        return Check(name, NOT_SEEN, f"event log {len(log):,} bytes; the ACPI TPM2 table names no log area (or could not be read)")
    room = area[0] - len(log)
    seen = (f"event log {len(log):,} bytes; the firmware's minimum log area (LAML) {area[0]:,} bytes; {room:,} bytes left. The key entry "
            "of 0.1.8 adds about 1,422 bytes to every start (E-076's tester)")
    if room > 0:
        return Check(name, PASS, seen)
    mb1 = next((c.get("status") for c in status.get("checks") or [] if c.get("id") == "MB-1"), None)
    if mb1 == "pass":
        return Check(name, INFO, seen + ". LAML is only a minimum, and MB-1 passes (the log replays to the TPM's PCRs), so it fitted")
    return Check(name, FAIL, seen + f". MB-1 of tgos status: {mb1 or 'not known'}")


def check_tpm(pc: PC) -> Check:
    rc, out, err = pc.sh("tpm2_getcap", "-T", "device:/dev/tpmrm0", "properties-fixed")
    raw = {"tpm-properties-fixed.txt": out if rc == 0 else f"exit {rc}\n{err}"}
    try:
        cert, defect = known_certificate(pc.ek())
        ek = (f"EK certificate (RSA, NV 0x01C00002; neither it nor its serial number is stored): issuer "
              f"{cert.issuer.rfc4514_string() or '(empty)'}" + (f"; not strict DER, read as the verifier reads it: {defect}" if defect else ""))
    except Exception as exc:                                # noqa: BLE001 - shown only
        ek = f"EK certificate not read ({exc.__class__.__name__}: {str(exc)[:200]})"
    raw["tpm-properties-fixed.txt"] += f"\n{ek}\n"
    maker = re.search(r"TPM2_PT_MANUFACTURER:\s*\n?\s*raw:\s*(\S+)\s*\n?\s*value:\s*\"?([^\"\n]*)", out)
    seen = (f"tpm2_getcap exit {rc}" + (f", manufacturer {maker.group(2).strip()}" if maker else "")) + f"; {ek}"
    return Check("TPM (shown only)", INFO, seen, raw)


def alg(a: int) -> str:
    return f"0x{a:04x} ({ALG_NAMES.get(a, 'unknown')})"


def ek_template(s, pub) -> list[str]:
    """The template's fields of the public area `pub` (structures `s`), one per line; never its unique field (the key)."""
    lines = [f"type: {alg(pub.type)}", f"nameAlg: {alg(pub.name_alg)}",
             f"objectAttributes: 0x{pub.attributes:08x} ({', '.join(pub.attribute_names()) or 'none'})",
             f"authPolicy: {pub.auth_policy.hex() or '(empty)'} ({len(pub.auth_policy)} bytes"
             + ("; template L-1's PolicySecret(TPM_RH_ENDORSEMENT))" if pub.auth_policy == s.EK_L1_POLICY else ")")]
    if pub.type != s.ALG_RSA:
        return lines + [f"area: {len(pub.raw)} bytes; not an RSA key, so no further fields are read"]
    # TPMT_PUBLIC: type, nameAlg, objectAttributes (8 bytes), authPolicy (2 + n), symmetric (2, or 6 with keyBits and mode), scheme
    # (2, or 4 with its hash), keyBits (2), then the exponent (4) as written: parse_public turns 0 into 65537
    at = 10 + len(pub.auth_policy) + (2 if pub.sym_alg == s.ALG_NULL else 6) + (4 if pub.scheme in (s.ALG_RSASSA, s.ALG_RSAPSS, s.ALG_OAEP)
                                                                                 else 2) + 2
    exponent = int.from_bytes(pub.raw[at:at + 4], "big")
    return lines + [
        "symmetric: " + (alg(pub.sym_alg) if pub.sym_alg == s.ALG_NULL else f"{alg(pub.sym_alg)} {pub.sym_bits} bits, mode {alg(pub.sym_mode)}"),
        f"scheme: {alg(pub.scheme)}" + (f", hash {alg(pub.scheme_hash)}" if pub.scheme_hash != s.ALG_NULL else ""),
        f"keyBits: {pub.rsa_bits}",
        f"exponent as written: 0x{exponent:08x}" + (" (0 stands for 65537)" if exponent == 0 else ""),
        f"area: {len(pub.raw)} bytes (TPMT_PUBLIC); its unique field, the modulus, has {int.from_bytes(pub.rsa_modulus, 'big').bit_length()} "
        "bits and is not stored"]


def check_ek_template(pc: PC) -> Check:
    """--ek-template (D-123, E-228): is the RSA EK that the agent makes the TCG template L-1? Only the template is reported."""
    name = "Endorsement key's template (D-123)"
    rc, out, err = pc.sh(*EK_STATE)
    flags = {k: re.findall(rf"^\s+{k}:\s+([01])\s*$", out, re.M) for k in ("endorsementAuthSet", "ehEnable", "inLockout")}
    said = ", ".join(f"{k} {v[0] if len(v) == 1 else '?'}" for k, v in flags.items())
    raw = {"tpm-ek-template.txt": f"tpm2_getcap properties-variable: exit {rc}; {said}\n"}
    if rc != 0 or any(len(v) != 1 for v in flags.values()):
        why = f"tpm2_getcap properties-variable did not answer (exit {rc}; {(err.strip().splitlines() or [''])[0][:200]})" if rc != 0 else \
            f"tpm2_getcap properties-variable did not show the endorsement hierarchy's state ({said})"
        return Check(name, NOT_SEEN, why + ": no key was made", raw)
    if flags["endorsementAuthSet"] != ["0"] or flags["ehEnable"] != ["1"] or flags["inLockout"] != ["0"]:
        return Check(name, NOT_SEEN, f"{said}: the key is made only when the endorsement hierarchy is switched on and has no password and the "
                     "TPM is not in lockout, so no key was made and no password was tried", raw)
    where, s = pc.checker()
    if s is None:
        return Check(name, NOT_SEEN, "neither this checkout nor the installed version has check_endorsement_key (D-123): no key was made", raw)
    rc, area, err = pc.ek_area()
    raw["tpm-ek-template.txt"] += f"{' '.join(EK_CREATE)} (in a temporary folder, deleted): exit {rc}\n"
    if rc != 0 or area is None:
        first = (err.strip().splitlines() or [""])[0][:200]
        return Check(name, NOT_SEEN, f"tpm2_createek exit {rc}" + (f" ({first})" if first else "") + "; ek.pub not read", raw)
    try:
        pub = s.parse_public(area)
        fields = ek_template(s, pub)
        problems = s.check_endorsement_key(pub)
    except Exception as exc:                                # noqa: BLE001 - shown only; the parser names offsets, never bytes
        return Check(name, NOT_SEEN, f"the public area that tpm2_createek wrote was not read ({exc.__class__.__name__}: {str(exc)[:200]})", raw)
    answer = "accepted: template L-1" if not problems else "refused: " + "; ".join(problems)
    raw["tpm-ek-template.txt"] += "".join(f"{f}\n" for f in fields) + f"check_endorsement_key ({where}): {answer}\n"
    short_fields = "; ".join(f for f in fields if f.split(":")[0] in ("objectAttributes", "keyBits", "exponent as written"))
    return Check(name, PASS if not problems else FAIL,
                 f"check_endorsement_key {answer} ({where}); {short_fields}; {len(pub.raw)} bytes; the key itself is not stored", raw)


def check_system(pc: PC) -> Check:
    name = "Start of the system"
    frc, failed, ferr = pc.sh("systemctl", "--failed", "--plain", "--no-legend", "--no-pager")
    _, analyze, aerr = pc.sh("systemd-analyze", "time")
    _, timer, _ = pc.sh("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState")
    adjtime = (pc.text("/etc/adjtime") or "").splitlines()
    rtc = adjtime[2].strip() if len(adjtime) >= 3 else "not set (no /etc/adjtime: UTC)"
    ks = pc.text("/root/tgos-ks-clock.log")
    units = [ln.split()[0] for ln in failed.splitlines() if ln.strip()]
    named = [u for u in units if IMAGE_UNITS.match(u)]
    other = len(units) - len(named)
    failed_text = (f"{len(units)} failed unit{'s' if len(units) != 1 else ''}" + (f": {', '.join(named)}" if named else "")
                   + (f"{' and' if named else ':'} {other} other{'s' if other != 1 else ''} not named here (a unit's name can carry a disk "
                      "id or a folder's name; `systemctl --failed` shows them)" if other else ""))
    first = (analyze.strip().splitlines() or aerr.strip().splitlines() or ["systemd-analyze said nothing"])[0][:200]
    raw = {"system.txt": f"{failed_text}\nsystemd-analyze time: {first}\nclock chip (/etc/adjtime): {rtc}\nuupd.timer: {timer}\n"
           + f"/root/tgos-ks-clock.log: {'present, below' if ks is not None else 'not there (the installer of the 0.1.8 ISO writes it)'}\n"
           + (ks or "")}
    if frc != 0:
        return Check(name, NOT_SEEN, f"systemctl --failed did not answer (exit {frc}; {(ferr.strip().splitlines() or [''])[0][:200]}); "
                     f"{first}", raw)
    seen = (f"{failed_text}; {first}; clock chip {rtc}; uupd.timer " + " ".join(timer.split())
            + ("; the installer's clock log is there" if ks is not None else ""))
    return Check(name, FAIL if units else PASS, seen, raw)


# --- the report ----------------------------------------------------------------------------------------------------------------------
def level(pc: PC) -> str:
    rc, out, _ = pc.sh("systemd-detect-virt")
    kind = out.strip()
    if rc == 1 and kind == "none":
        return "PHYSICAL"
    if rc == 0 and kind and kind != "none":
        return f"VIRTUAL, {kind}"
    return "level unknown: systemd-detect-virt did not answer"


def report(pc: PC, scrub, when: float | None = None, ek=None) -> tuple[list[Check], dict, str]:
    """The checks and the folder's files, with everything read from the PC scrubbed (and nothing else: review F12); and the
    version's label. With --ek-template, `ek(label)` names what is wrong with the folder that the report will be written to, and
    the key is made only when it names nothing (review F3: no key for a report that cannot be written)."""
    cmdline_text = (pc.text("/proc/cmdline") or "").strip()
    cmdline = cmdline_text.split()
    version, info = check_version(pc)
    status_now, status = check_status_now(pc)
    checks = [version, check_first_start(pc, cmdline_text), check_status_at_start(pc), check_warning(pc), status_now,
              check_gpu(pc, cmdline), check_greenboot(pc), check_boot_entries(pc, cmdline), check_event_log(pc, status), check_tpm(pc),
              check_system(pc)]
    ver = (info.get("booted") or {}).get("version") or "unknown"
    m = TGOS_VERSION.search(ver)
    label = ".".join(m.groups()) if m else re.sub(r"[^A-Za-z0-9.]+", "-", scrub(ver))
    if pre_release(info.get("booted")):
        label += "-pre-release-" + str(info["booted"].get("container-image-reference-digest") or "unknown")[7:19]
    if ek is not None and not ek(label):
        checks.append(check_ek_template(pc))
    for c in checks:
        c.seen = " ".join(scrub(c.seen).replace("|", "/").split())
        c.raw = {k: scrub(v) for k, v in c.raw.items()}
    t = time.gmtime(when if when is not None else time.time())
    up = (pc.text("/proc/uptime") or "0").split()[0]
    lines = [f"# First start of TGOS {label} ({level(pc)}, {time.strftime('%Y-%m-%d %H:%M', t)} UTC)", "",
             f"Made by `tools/first-start-report.py`, read-only, {float(up):.0f} s after this start. It names what it saw, not why. Raw output "
             "is in raw/; in what was read, the PC's names, UUIDs, MAC addresses, disk ids, e-mail addresses, home folders, certificates "
             "and the TPM's reset count are replaced.", "",
             "| Check | Result | What was seen |", "|---|---|---|"]
    lines += [f"| {c.name} | {c.state} | {c.seen} |" for c in checks]
    lines += ["", "Kernel command line, scrubbed: `" + scrub(cmdline_text) + "`", "",
              "## Not done by this report", "",
              "- Look at the dashboard: it should say MET without \"Refresh\" (it reads the file named in the status row).",
              "- Task 3's attestation by the real TPM (`sudo tgos attest` against a verifier, docs/physical-validation.md): a separate step.",
              "- Let the monitor sleep once, then wake it: the screen must come back, and power/control must still read `on` (KI-80).", ""]
    if ek is None:
        lines[-1:] = ["- The endorsement key's template (D-123): read only with `--ek-template`, which makes the agent's transient key "
                      "in the TPM.", ""]
    files = {"report.md": "\n".join(lines), "raw/cmdline.txt": scrub(cmdline_text) + "\n"}
    for c in checks:
        files.update({f"raw/{k}": v for k, v in c.raw.items()})
    return checks, files, label


def outdir(out: Path) -> str:
    if out.is_symlink():
        return f"{out} is a symbolic link: nothing written"
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        return f"{out} exists and is not an empty folder: nothing written"
    return ""


def write_folder(out: Path, files: dict[str, str]) -> None:
    """Make OUTDIR (or take the empty one) and its files through directory handles, never following a link, and give what was
    made to the person who ran sudo (review F4)."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        os.mkdir(out, 0o700)
    except FileExistsError:
        pass
    top = os.open(out, flags)
    fds = {"": top}
    try:
        os.fchmod(top, 0o700)
        for rel in sorted(files):
            parent, _, leaf = rel.rpartition("/")
            if parent not in fds:
                os.mkdir(parent, 0o755, dir_fd=top)
                fds[parent] = os.open(parent, flags, dir_fd=top)
            fd = os.open(leaf, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=fds[parent])
            with os.fdopen(fd, "wb") as f:                  # writes all of it, or raises
                f.write(files[rel].encode())
                give(fd)
        for fd in fds.values():
            give(fd)
    finally:
        for fd in fds.values():
            os.close(fd)


def give(fd: int) -> None:
    uid, gid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
    if uid.isdigit() and gid.isdigit():
        try:
            os.fchown(fd, int(uid), int(gid))
        except OSError:
            pass                                            # a file system without owners (FAT): the folder stays root's


def main(argv: list[str] | None = None, pc: PC | None = None, when: float | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ek = "--ek-template" in argv
    argv = [a for a in argv if a != "--ek-template"]
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    if pc is None:
        if os.geteuid() != 0:
            print("first-start-report must run as root (it reads the event log, the journal and GRUB's environment): use sudo",
                  file=sys.stderr)
            return 2
        pc = PC()
    if argv and (problem := outdir(Path(argv[0]))):
        print(problem, file=sys.stderr)
        return 2
    found = names(pc)
    t = time.gmtime(when if when is not None else time.time())

    def folder(label: str) -> Path:
        return Path(argv[0]) if argv else Path(f"first-start-{label}-{time.strftime('%Y-%m-%d', t)}")
    checks, files, label = report(pc, scrubber(found), when, (lambda label: outdir(folder(label))) if ek else None)
    out = folder(label)
    if problem := outdir(out):
        print(problem, file=sys.stderr)
        return 2
    hits = search(files, found)
    files["report.md"] += "\n## Ready to commit?\n\n" + (
        "Yes: the search of CONTRIBUTING.md rule 4's kinds and for this PC's names found nothing.\n" if not hits else
        f"**NO.** The search found {len(hits)} places that still look private (file:line): {', '.join(hits[:30])}. Read them "
        "before anything is committed.\n")
    for c in checks:
        print(f"{c.state:8}  {c.name}: {c.seen}")
    try:
        write_folder(out, files)
    except OSError as exc:
        print(f"NOT complete: {out} could not be written whole ({exc.strerror}). Delete that folder, make room, and run this again.", file=sys.stderr)
        return 2
    print(f"written: {out}/report.md" + (f"; NOT ready to commit: {len(hits)} places look private" if hits else ""))
    if hits:
        return 3
    return 1 if any(c.state in (FAIL, NOT_SEEN) for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
