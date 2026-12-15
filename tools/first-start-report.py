#!/usr/bin/python3
"""A read-only report of a real PC's first start of a new TGOS version, ready to commit as PHYSICAL evidence (roadmap tasks 2 and 3; E-225).

usage: sudo python3 -I tools/first-start-report.py [OUTDIR]

Run it once after the login, in the start that should be checked. OUTDIR must not exist yet, or be empty; the default is
first-start-<version>-<UTC date> in the current folder. It gets report.md, a table of the checks below with PASS, FAIL, NOT SEEN or
INFO and what was seen, and raw/ with what each check read.

  version       which version runs, which one is the other boot entry, and which one is loaded (rpm-ostree status --json); a change
                of version is the running version, as the default entry, after an older one. Local rpm-ostree changes are counted,
                never named (they are the owner's private setup).
  status        tgos-status.service at this start: the verdict of its first snapshot (the journal's "wrote ... verdict" line) and
                what it waited for; /run/tgos/status.json, which the dashboard reads
  warning       no CryptographyDeprecationWarning in this start's journal (KI-02)
  status-now    sudo tgos status --json now: exit code 0 and the verdict met
  gpu           journalctl -k -t tgos-gpu-runtime-pm says "switched off for this boot", every AMD display device's power/control
                says "on", and amdgpu.runpm=0 is not on the kernel command line (KI-80, E-148); amdgpu.ppfeaturemask is named
  greenboot     greenboot's health check of this start passed and saw no fallback; GRUB's environment (only greenboot's, GRUB's
                and TGOS's own variables) and whether /boot/grub2/grub.cfg has greenboot's counting lines (KI-10, KI-115, KI-116)
  boot-entries  the mode on the command line, and tgos bootentries status --json: block up to date, the key file current
  event-log     the size of the firmware's event log against the log area that the firmware announces (LAML in the ACPI TPM2 table)
  tpm           tpm2_getcap properties-fixed, and the EK certificate's issuer and subject (the certificate itself is never stored)
  system        failed units, systemd-analyze time, the clock chip's setting, the daily update's timer, the installer's clock log

It only reads. It starts and stops nothing, writes nothing outside OUTDIR, sends the TPM only TPM2_GetCapability, TPM2_NV_ReadPublic
and TPM2_NV_Read of the EK certificate's index (with the index's own empty password, and only when the index is exempt from the
dictionary-attack counter: src/tgos/status/ekroca.py), creates no TPM object, session or handle, and does not attest: task 3's
attestation is a separate step. The commands it runs are READ_ONLY below.

Before anything is written, the PC's network names and user names (from /etc/passwd), their home folders, UUIDs (disk and
partition ids, the boot id), MAC addresses, disk ids, e-mail addresses and certificates are replaced. Then every written file is
searched with the pattern of CLAUDE.md rule 4 and for the names; a hit names the file and line, never the text, and the report then
says that the folder is NOT ready to commit. The folder belongs to the person who ran sudo (SUDO_UID) and only they can read it.

Exit status: 0 every check PASS or INFO; 1 a check FAIL or NOT SEEN; 2 not root, or OUTDIR not empty; 3 the search found something.
"""
from __future__ import annotations

import json
import os
import re
import socket
import struct
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

PASS, FAIL, NOT_SEEN, INFO = "PASS", "FAIL", "NOT SEEN", "INFO"
TGOS = "/usr/bin/tgos"
READ_ONLY = (
    ("rpm-ostree", "status", "--json"),
    ("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager"),
    ("journalctl", "-b", "-o", "cat", "--no-pager"),
    (TGOS, "status", "--json"),
    ("journalctl", "-b", "-k", "-t", "tgos-gpu-runtime-pm", "-o", "cat", "--no-pager"),
    ("systemctl", "show", "greenboot-healthcheck.service", "--property=Result,ActiveState,ExecMainStatus"),
    ("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager"),
    ("grub2-editenv", "/boot/grub2/grubenv", "list"),
    (TGOS, "bootentries", "status", "--json"),
    ("tpm2_getcap", "properties-fixed"),
    ("systemd-analyze", "time"),
    ("systemctl", "--failed", "--plain", "--no-legend", "--no-pager"),
    ("timedatectl", "show", "--property=LocalRTC,NTPSynchronized"),
    ("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState"),
)
# GRUB's environment: only these variables are reported (a grubenv can hold kernelopts with the root file system's UUID)
GRUB_VARS = ("boot_success", "boot_counter", "boot_indeterminate", "fallback", "greenboot_next_deployment_id", "tgos_counted",
             "saved_entry", "next_entry", "menu_auto_hide")
GENERIC_HOSTS = {"localhost", "localhost.localdomain", "bazzite", "fedora", "tgos", "lab-pc"}   # the default names say nothing
TGOS_VERSION = re.compile(r"-tgos\.(\d+)\.(\d+)\.(\d+)$")
VERDICT_LINE = re.compile(r"EAC v2 local verdict (\S+?)(?:;|$)")
# The kinds of CLAUDE.md rule 4's pattern: home folders, e-mail addresses, MAC addresses, disk ids (as whole words here, so that "data-" is
# not one) and certificates
PRIVATE = re.compile(r"/home/|/var/home|@[a-z0-9.-]+\.(com|org|net)|([0-9a-f]{2}:){5}|(?<![A-Za-z0-9])(ata|wwn)-|BEGIN CERTIFICATE")


def _src() -> str:
    """The installed tgos package (the version that runs), else the repository's own."""
    for p in (Path("/usr/lib/tgos/src"), Path(__file__).resolve().parent.parent / "src"):
        if (p / "tgos" / "__init__.py").is_file():
            return str(p)
    return ""


def run_command(argv: tuple[str, ...]) -> tuple[int | None, str, str]:
    """(exit code, stdout, stderr); None and the error when the program is missing or does not end within two minutes."""
    try:
        p = subprocess.run(list(argv), capture_output=True, text=True, errors="replace", timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "", f"{exc.__class__.__name__}: {exc}"
    return p.returncode, p.stdout, p.stderr


def read_ek_certificate() -> bytes:
    sys.path.insert(0, _src())
    from tgos.status import ekroca, tpminfo                 # noqa: PLC0415 - only on the PC, as root
    return ekroca.read_certificate(tpminfo.send_linux)


@dataclass
class PC:
    """What the report reads: files under `root`, the commands of READ_ONLY through `run`, the EK certificate through `ek`."""
    root: Path = Path("/")
    run: object = run_command
    ek: object = read_ek_certificate
    commands: list = field(default_factory=list)

    def sh(self, *argv: str) -> tuple[int | None, str, str]:
        if argv not in READ_ONLY:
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


# --- what the PC is called: replaced before anything is written ---------------------------------------------------------------------
def names(pc: PC) -> list[str]:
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
    return sorted({n for n in hosts | users if n and n not in ("root", "user")}, key=len, reverse=True)


def scrubber(found: list[str]):
    word = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])", re.I) for n in found]
    subs = [
        (re.compile(r"-----BEGIN [A-Z ]+-----.*?-----END [A-Z ]+-----", re.S), "<certificate removed>"),
        (re.compile(r"(/var)?/home/[^/\s\"']+"), "<home>"),
        (re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"), "<uuid>"),
        (re.compile(r"(?<![0-9A-Fa-f:])([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])"), "<mac>"),
        (re.compile(r"\b(?:(?:ata|nvme|usb|scsi)-[A-Za-z0-9]+[_.][^\s\"',]*|wwn-0x[0-9A-Fa-f]+)"), "<disk id>"),
        (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<e-mail>"),
    ]

    def scrub(text: str) -> str:
        for rx, new in subs:
            text = rx.sub(new, text)
        for rx in word:
            text = rx.sub("user", text)
        return text
    return scrub


def search(folder: Path, found: list[str]) -> list[str]:
    """Every place in the folder's files that still looks private: 'file:line', never the text."""
    word = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])", re.I) for n in found]
    hits = []
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            if PRIVATE.search(line) or any(rx.search(line) for rx in word):
                hits.append(f"{f.relative_to(folder)}:{i}")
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
    if now and before and now > before:
        return Check("A new version started", PASS, seen, raw), info
    return Check("A new version started", NOT_SEEN, seen + ". No change to a newer TGOS version is seen in the boot entries", raw), info


def _journal_lines(out: str) -> list[tuple[float, str]]:
    lines = []
    for row in out.splitlines():
        try:
            e = json.loads(row)
        except ValueError:
            continue
        msg = e.get("MESSAGE", "")
        if isinstance(msg, list):                       # journalctl gives a message that is not UTF-8 as a list of bytes
            msg = bytes(b for b in msg if isinstance(b, int) and 0 <= b < 256).decode(errors="replace")
        try:
            mono = int(e.get("__MONOTONIC_TIMESTAMP", "0")) / 1e6
        except (TypeError, ValueError):
            mono = 0.0
        lines.append((mono, str(msg)))
    return lines


def _trim(status: dict) -> dict:
    """A status without the saved attestation (its subject names the TPM)."""
    status = dict(status)
    att = status.pop("last_attestation", None)
    status.pop("last_attestation_check", None)
    status["last_attestation"] = "left out by tools/first-start-report.py" if att else None
    return status


def check_status_at_start(pc: PC) -> Check:
    rc, out, err = pc.sh("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager")
    lines = _journal_lines(out)
    journal = "".join(f"{t:10.3f} s  {m}\n" for t, m in lines) or f"(no lines; journalctl exit {rc}; {err.strip()[:200]})\n"
    raw = {"tgos-status-journal.txt": journal}
    waited = [m for _, m in lines if m.startswith(("waited ", "did not wait "))]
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
    first = next(((t, m) for t, m in lines if m.startswith("wrote ") and VERDICT_LINE.search(m)), None)
    if first is None:
        return Check("Status check during the start (tgos-status.service)", NOT_SEEN,
                     f"no snapshot line of this start in the journal; {file_text}", raw)
    verdict = VERDICT_LINE.search(first[1]).group(1)
    seen = (f"first snapshot at {first[0]:.1f} s: verdict {verdict}; "
            + (f"it {waited[0][:300]}" if waited else "it waited for nothing") + f"; {file_text}")
    return Check("Status check during the start (tgos-status.service)", PASS if verdict == "met" else FAIL, seen, raw)


def check_warning(pc: PC) -> Check:
    rc, out, err = pc.sh("journalctl", "-b", "-o", "cat", "--no-pager")
    if rc is None or (rc != 0 and not out):
        return Check("No CryptographyDeprecationWarning in this start (KI-02)", NOT_SEEN, f"journalctl failed: {err.strip()[:200]}")
    hits = [ln for ln in out.splitlines() if "CryptographyDeprecationWarning" in ln]
    n = len(out.splitlines())
    if not n:
        return Check("No CryptographyDeprecationWarning in this start (KI-02)", NOT_SEEN, "this start's journal has no lines")
    if hits:
        return Check("No CryptographyDeprecationWarning in this start (KI-02)", FAIL, f"{len(hits)} of {n} lines of this start's journal",
                     {"cryptography-warning.txt": "\n".join(hits[:20]) + "\n"})
    return Check("No CryptographyDeprecationWarning in this start (KI-02)", PASS, f"none in {n} lines of this start's journal")


def check_status_now(pc: PC) -> Check:
    rc, out, err = pc.sh(TGOS, "status", "--json")
    try:
        status = json.loads(out)
        state = (status.get("verdict") or {}).get("state")
    except (ValueError, AttributeError):
        return Check("sudo tgos status now", NOT_SEEN, f"no JSON (exit {rc}; {err.strip()[:200]})",
                     {"tgos-status-now.txt": f"exit {rc}\n{out}\n{err}"})
    failing = [f"{c.get('id')} {c.get('status')}" for c in status.get("checks") or [] if c.get("status") not in ("pass", "n/a")]
    raw = {"tgos-status-now.json": json.dumps(_trim(status), indent=2) + "\n"}
    seen = f"exit {rc}, verdict {state}" + (f"; not pass: {', '.join(failing)}" if failing else "; every check pass or n/a")
    return Check("sudo tgos status now", PASS if rc == 0 and state == "met" else FAIL, seen, raw)


def amd_display_devices(pc: PC) -> list[tuple[str, str, str]]:
    found = []
    base = pc.path("/sys/bus/pci/devices")
    for dev in sorted(base.iterdir()) if base.is_dir() else []:
        rd = lambda n: (pc.text(f"/sys/bus/pci/devices/{dev.name}/{n}") or "").strip()   # noqa: E731
        if rd("vendor").lower() == "0x1002" and rd("class").lower().startswith("0x03"):
            found.append((dev.name, rd("power/control") or "unreadable", rd("power/runtime_status") or "unreadable"))
    return found


def check_gpu(pc: PC, cmdline: list[str]) -> Check:
    rc, out, err = pc.sh("journalctl", "-b", "-k", "-t", "tgos-gpu-runtime-pm", "-o", "cat", "--no-pager")
    said = [ln for ln in out.splitlines() if ln.strip()]
    devices = amd_display_devices(pc)
    runpm0 = "amdgpu.runpm=0" in cmdline
    mask = [t for t in cmdline if t.startswith("amdgpu.ppfeaturemask=")]
    raw = {"gpu.txt": "journalctl -k -t tgos-gpu-runtime-pm (this start):\n" + ("".join(f"  {ln}\n" for ln in said) or "  (no lines)\n")
           + "AMD display devices (slot, power/control, power/runtime_status):\n"
           + ("".join(f"  {s} {c} {r}\n" for s, c, r in devices) or "  (none)\n")
           + f"amdgpu.runpm=0 on the command line: {runpm0}\namdgpu.ppfeaturemask on it: {', '.join(mask) or 'no'}\n"}
    if not devices:
        return Check("Graphics card kept powered (KI-80)", NOT_SEEN, "no AMD display device", raw)
    off = any("switched off for this boot" in ln for ln in said)
    on = all(c == "on" for _, c, _ in devices)
    seen = (("the rule says \"switched off for this boot\"" if off else "the rule's line \"switched off for this boot\" is missing")
            + f"; power/control {', '.join(c for _, c, _ in devices)}; amdgpu.runpm=0 {'IS' if runpm0 else 'is not'} on the command line; "
            + (f"{mask[0]} kept" if mask else "no amdgpu.ppfeaturemask"))
    return Check("Graphics card kept powered (KI-80)", PASS if off and on and not runpm0 else FAIL, seen, raw)


def check_greenboot(pc: PC) -> Check:
    _, show, _ = pc.sh("systemctl", "show", "greenboot-healthcheck.service", "--property=Result,ActiveState,ExecMainStatus")
    _, out, _ = pc.sh("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager")
    rc, env_out, env_err = pc.sh("grub2-editenv", "/boot/grub2/grubenv", "list")
    env = {}
    for ln in env_out.splitlines():
        k, sep, v = ln.partition("=")
        if sep and k in GRUB_VARS:
            env[k] = v
    cfg = pc.text("/boot/grub2/grub.cfg")
    if cfg is None:
        cfg_text = "/boot/grub2/grub.cfg could not be read"
    else:
        counting = sum(1 for ln in cfg.splitlines() if "boot_counter" in ln)
        glued = "save_env boot_success###" in cfg.replace(" ###", "###")
        cfg_text = (f"/boot/grub2/grub.cfg: {counting} lines with boot_counter (greenboot's counting), "
                    + ("the glued line 'save_env boot_success### END ...' of greenboot 0.16.5 and older (E-177 fact 2)" if glued
                       else "no glued 'save_env boot_success###' line"))
    lines = [ln for ln in out.splitlines() if ln.strip()]
    passed = any("health-check passed" in ln.lower() for ln in lines)
    fallback = [ln for ln in lines if "fallback" in ln.lower() and "detected" in ln.lower()]
    raw = {"greenboot.txt": f"systemctl show greenboot-healthcheck.service:\n{show}\njournal of this start:\n{out}\n"
           + "GRUB's environment (greenboot's, GRUB's and TGOS's variables only):\n"
           + ("".join(f"  {k}={v}\n" for k, v in env.items()) or f"  (none; grub2-editenv exit {rc} {env_err.strip()[:200]})\n")
           + cfg_text + "\n"}
    seen = (("passed" if passed else "no 'health-check passed' line") + ("; " + fallback[0].strip()[:200] if fallback else "")
            + "; GRUB's environment: " + (", ".join(f"{k}={v}" for k, v in env.items()) or "none of those variables") + f"; {cfg_text}")
    if not lines:
        return Check("greenboot's health check of this start", NOT_SEEN, "no journal lines of greenboot's health check in this start; "
                     + seen.partition("; ")[2], raw)
    return Check("greenboot's health check of this start", PASS if passed and not fallback else FAIL, seen, raw)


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
    drivers/char/tpm/eventlog/acpi.c reads them the same way. None for a table without them."""
    if not table or len(table) < 76 or table[:4] != b"TPM2" or struct.unpack_from("<I", table, 4)[0] < 76:
        return None
    return struct.unpack_from("<I", table, 64)[0], struct.unpack_from("<Q", table, 68)[0]


def check_event_log(pc: PC) -> Check:
    log = pc.data("/sys/kernel/security/tpm0/binary_bios_measurements")
    area = laml(pc.data("/sys/firmware/acpi/tables/TPM2"))
    if log is None:
        return Check("Event log fits the firmware's log area", NOT_SEEN, "the event log could not be read")
    if area is None:
        return Check("Event log fits the firmware's log area", NOT_SEEN,
                     f"event log {len(log):,} bytes; the ACPI TPM2 table names no log area (or could not be read)")
    room = area[0] - len(log)
    seen = (f"event log {len(log):,} bytes; the firmware's minimum log area (LAML) {area[0]:,} bytes; {room:,} bytes left. The key entry "
            "of 0.1.8 adds about 1,422 bytes to every start (E-076's prover)")
    return Check("Event log fits the firmware's log area", PASS if room > 0 else FAIL, seen)


def check_tpm(pc: PC) -> Check:
    rc, out, err = pc.sh("tpm2_getcap", "properties-fixed")
    raw = {"tpm-properties-fixed.txt": out if rc == 0 else f"exit {rc}\n{err}"}
    try:
        from cryptography import x509                        # noqa: PLC0415 - in the image (python3-cryptography)
        cert = x509.load_der_x509_certificate(pc.ek())
        ek = f"EK certificate (RSA, NV 0x01C00002; not stored): issuer {cert.issuer.rfc4514_string() or '(empty)'}; " \
             f"subject {cert.subject.rfc4514_string() or '(empty)'}"
    except Exception as exc:                                # noqa: BLE001 - shown only
        ek = f"EK certificate not read ({exc.__class__.__name__}: {str(exc)[:200]})"
    raw["tpm-properties-fixed.txt"] += f"\n{ek}\n"
    maker = re.search(r"TPM2_PT_MANUFACTURER:\s*\n?\s*raw:\s*(\S+)\s*\n?\s*value:\s*\"?([^\"\n]*)", out)
    seen = (f"tpm2_getcap exit {rc}" + (f", manufacturer {maker.group(2).strip()}" if maker else "")) + f"; {ek}"
    return Check("TPM (shown only)", INFO, seen, raw)


def check_system(pc: PC) -> Check:
    frc, failed, ferr = pc.sh("systemctl", "--failed", "--plain", "--no-legend", "--no-pager")
    _, analyze, aerr = pc.sh("systemd-analyze", "time")
    _, clock, _ = pc.sh("timedatectl", "show", "--property=LocalRTC,NTPSynchronized")
    _, timer, _ = pc.sh("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState")
    ks = pc.text("/root/tgos-ks-clock.log")
    units = [ln.split()[0] for ln in failed.splitlines() if ln.strip()]
    raw = {"system.txt": f"failed units: {', '.join(units) or 'none'}\nsystemd-analyze time:\n{analyze or aerr}\n{clock}\nuupd.timer: {timer}\n"
           + f"/root/tgos-ks-clock.log: {'present, below' if ks is not None else 'not there (the installer of the 0.1.8 ISO writes it)'}\n"
           + (ks or "")}
    first = (analyze.strip().splitlines() or aerr.strip().splitlines() or ["systemd-analyze said nothing"])[0][:200]
    if frc != 0:
        return Check("Start of the system", NOT_SEEN, f"systemctl --failed did not answer (exit {frc}; "
                     f"{(ferr.strip().splitlines() or [''])[0][:200]}); {first}", raw)
    seen = (f"failed units: {', '.join(units) or 'none'}; {first}; "
            + " ".join(clock.split()) + "; uupd.timer " + " ".join(timer.split())
            + ("; the installer's clock log is there" if ks is not None else ""))
    return Check("Start of the system", FAIL if units else PASS, seen, raw)


# --- the report ----------------------------------------------------------------------------------------------------------------------
def report(pc: PC, when: float | None = None) -> tuple[list[Check], str, dict]:
    cmdline = (pc.text("/proc/cmdline") or "").split()
    version, info = check_version(pc)
    checks = [version, check_status_at_start(pc), check_warning(pc), check_status_now(pc), check_gpu(pc, cmdline), check_greenboot(pc),
              check_boot_entries(pc, cmdline), check_event_log(pc), check_tpm(pc), check_system(pc)]
    ver = (info.get("booted") or {}).get("version") or "unknown"
    m = TGOS_VERSION.search(ver)
    label = ".".join(m.groups()) if m else ver
    t = time.gmtime(when if when is not None else time.time())
    up = (pc.text("/proc/uptime") or "0").split()[0]
    lines = [f"# First start of TGOS {label} on a real PC (PHYSICAL, {time.strftime('%Y-%m-%d %H:%M', t)} UTC)", "",
             f"Made by `tools/first-start-report.py`, read-only, {float(up):.0f} s after this start. It names what it saw, not why. Raw output "
             "is in raw/; the PC's names, UUIDs, MAC addresses, disk ids, e-mail addresses and home folders are replaced.", "",
             "| Check | Result | What was seen |", "|---|---|---|"]
    lines += [f"| {c.name} | {c.state} | {' '.join(c.seen.replace('|', '/').split())} |" for c in checks]
    lines += ["", "Kernel command line, with UUIDs replaced: `" + " ".join(cmdline) + "`", "",
              "## Not done by this report", "",
              "- Look at the dashboard: it should say MET without \"Refresh\" (it reads the file named in the status row).",
              "- Task 3's attestation by the real TPM (`sudo tgos attest` against a verifier, docs/physical-validation.md): a separate step.",
              "- Let the monitor sleep once, then wake it: the screen must come back, and power/control must still read `on` (KI-80).", ""]
    return checks, "\n".join(lines), {"cmdline.txt": " ".join(cmdline) + "\n"}


def main(argv: list[str] | None = None, pc: PC | None = None, when: float | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    if pc is None:
        if os.geteuid() != 0:
            print("first-start-report must run as root (it reads the event log, the journal and GRUB's environment): use sudo",
                  file=sys.stderr)
            return 2
        pc = PC()
    checks, text, extra = report(pc, when)
    version = re.search(r"TGOS (\S+) on", text).group(1)
    t = time.gmtime(when if when is not None else time.time())
    out = Path(argv[0]) if argv else Path(f"first-start-{version}-{time.strftime('%Y-%m-%d', t)}")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        print(f"{out} exists and is not empty: nothing written", file=sys.stderr)
        return 2
    found = names(pc)
    scrub = scrubber(found)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    files = {"report.md": text}
    for c in checks:
        files.update({f"raw/{k}": v for k, v in c.raw.items()})
    files.update({f"raw/{k}": v for k, v in extra.items()})
    for rel, content in files.items():
        (out / rel).write_text(scrub(content))
    hits = search(out, found)
    with (out / "report.md").open("a") as f:
        f.write("\n## Ready to commit?\n\n" + ("Yes: the search of CLAUDE.md rule 4 and for this PC's names found nothing.\n" if not hits else
                f"**NO.** The search found {len(hits)} places that still look private (file:line): {', '.join(hits[:30])}. Read them "
                "before anything is committed.\n"))
    uid, gid = os.environ.get("SUDO_UID"), os.environ.get("SUDO_GID")
    if uid and gid and uid.isdigit() and gid.isdigit() and pc.root == Path("/"):
        for p in [out, *out.rglob("*")]:
            os.chown(p, int(uid), int(gid))
    for c in checks:
        print(f"{c.state:8}  {c.name}: {scrub(c.seen)}")
    print(f"written: {out}/report.md" + (f"; NOT ready to commit: {len(hits)} places look private" if hits else ""))
    if hits:
        return 3
    return 1 if any(c.state in (FAIL, NOT_SEEN) for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
