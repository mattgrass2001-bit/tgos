"""Run every kernel command line recorded in the repository through cmdline.k6_findings() and print what K-6 finds.

Audit CMD-1/CMD-2 fix: K-6 now also reads the line as systemd, dracut and kmod read /proc/cmdline. This script is run once on
the old code and once on the new one; the two outputs are compared with diff. Sources:

  * every TCG event log (raw or gzip) under tests/ and evidence/: the line measured.interpret() takes from PCR 8, and the body of
    every PCR 8 'kernel_cmdline: ' event;
  * every text file under tests/ and evidence/ (JSON values walked as strings): each 'BOOT_IMAGE=...' up to the end of its line,
    and each 'kernel_cmdline: ...' rest of line;
  * (second round, review RC-5) every TCG event log stored base64 inside a JSON value (raw or gzip), read as above;
  * (second round, review RC-5) every Python file under tests/ and evidence/: each string or bytes constant, as Python reads it
    (so an escaped tab is a tab), searched as text; a file Python cannot parse is searched as text;
  * data/protected-kargs.conf, put after the genuine Fedora 45 line of tests/vectors/fc45-generic (as the image does).

The lines themselves are not printed (some come from a real PC): each is named by the first 12 hex digits of its SHA-256, with the
number of places it was found and the first one. Run from the repository root:
  PYTHONPATH=src python3 -I evidence/audit-2026-12-15/fixes/recorded_lines.py .
(-I keeps the current directory off sys.path; PYTHONPATH still applies only without -I, so the script adds src itself.)
"""
from __future__ import annotations

import ast
import base64
import binascii
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(ROOT / "src"))

from tgos.eventlog import tcg              # noqa: E402
from tgos.policy import cmdline as kcmd    # noqa: E402
from tgos.policy import measured           # noqa: E402

SKIP = {".git", "__pycache__", ".pytest_cache"}
TEXT_RE = (re.compile(rb"BOOT_IMAGE=[^\r\n]*"), re.compile(rb"kernel_cmdline: ([^\r\n]*)"))
BASE64_RE = re.compile(r"[A-Za-z0-9+/=\s]{64,}")
lines: dict[bytes, list[str]] = {}


def add(line: bytes, where: str) -> None:
    line = line.rstrip(b"\x00")
    if line:
        lines.setdefault(line, []).append(where)


def from_log(raw: bytes, where: str) -> bool:
    try:
        log = tcg.parse(raw)
    except Exception:  # noqa: BLE001 - not an event log
        return False
    found = False
    for ev in log.events:
        if ev.pcr == 8 and ev.data.startswith(b"kernel_cmdline: "):
            add(ev.data[len(b"kernel_cmdline: "):], where + " (event)")
            found = True
    try:
        mb = measured.interpret(log)
        if mb.kernel_cmdline is not None:
            add(mb.kernel_cmdline.data, where + " (interpret)")
            found = True
    except Exception:  # noqa: BLE001
        pass
    return found


def walk_json(value, where: str) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, str) and k in ("kernel_cmdline", "cmdline", "proc_cmdline", "measured_cmdline"):
                add(v.encode("utf-8", "surrogateescape"), where + f" [{k}]")
            walk_json(v, where)
    elif isinstance(value, list):
        for v in value:
            walk_json(v, where)
    elif isinstance(value, str):
        from_text(value.encode("utf-8", "surrogateescape"), where + " (json)")
        if BASE64_RE.fullmatch(value):
            from_base64(value, where + " (json base64)")


def from_base64(value: str, where: str) -> None:
    """A TCG event log stored base64 in a JSON value (the agent's evidence files do this), raw or gzip."""
    try:
        raw = base64.b64decode(value, validate=False)
    except (binascii.Error, ValueError):
        return
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = gzip.decompress(raw)
        except (OSError, EOFError):
            return
    from_log(raw, where)


def from_python(data: bytes, where: str) -> None:
    """Every str and bytes constant of a Python file, as Python reads it (the tests write lines with escapes such as \\t)."""
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError):
        from_text(data, where)
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            value = node.value
            if isinstance(value, str):                  # as cmdline.parse() turns text into bytes
                try:
                    value = value.encode("utf-8", "surrogateescape")
                except UnicodeEncodeError:
                    value = value.encode("utf-8", "replace")
            from_text(value, where + " (python)")


def from_text(data: bytes, where: str) -> None:
    for m in TEXT_RE[0].finditer(data):
        add(m.group(0), where)
    for m in TEXT_RE[1].finditer(data):
        add(m.group(1), where)


def main() -> None:
    for top in ("tests", "evidence"):
        for path in sorted((ROOT / top).rglob("*")):
            if not path.is_file() or SKIP & set(path.parts):
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("evidence/audit-2026-12-15/fixes/"):
                continue                                   # this script's own outputs
            data = path.read_bytes()
            if path.suffix == ".gz":
                try:
                    data = gzip.decompress(data)
                except OSError:
                    continue
            if path.suffix == ".py":
                if b"kernel_cmdline" in data or b"BOOT_IMAGE" in data:
                    from_python(data, rel)
                continue
            if path.suffix == ".json" and b"kernel_cmdline" not in data and b"BOOT_IMAGE" not in data:
                try:
                    walk_json(json.loads(data), rel)          # only its base64 event logs can hold a line
                except (ValueError, UnicodeDecodeError):
                    pass
                continue
            if b"kernel_cmdline" not in data and b"BOOT_IMAGE" not in data:
                continue
            if b"\x00" in data[:4096] and from_log(data, rel):
                continue
            if path.suffix == ".json":
                try:
                    walk_json(json.loads(data), rel)
                    continue
                except (ValueError, UnicodeDecodeError):
                    pass
            from_text(data, rel)
    stock = next(e for e in tcg.parse((ROOT / "tests/vectors/fc45-generic/eventlog.bin").read_bytes()).events
                 if e.pcr == 8 and e.data.startswith(b"kernel_cmdline: ")).data[16:].rstrip(b"\x00")
    kargs = [s.split("#", 1)[0].strip() for s in (ROOT / "data/protected-kargs.conf").read_text().splitlines()]
    for lsm in ("yama,integrity,selinux,bpf,landlock,ipe", "lockdown,capability,yama,integrity,selinux,bpf,landlock,ipe"):
        add(stock + b" " + " ".join(k.replace("@LSM@", lsm) for k in kargs if k).encode(), "data/protected-kargs.conf")
    print(f"# {len(lines)} distinct lines from {sum(len(v) for v in lines.values())} places")
    for line in sorted(lines, key=lambda b: hashlib.sha256(b).hexdigest()):
        k6 = kcmd.k6_findings(kcmd.parse(line))
        print(f"{hashlib.sha256(line).hexdigest()[:12]} found={len(lines[line])} first={lines[line][0]}")
        print(f"  gating={len(k6.gating)} advisory={len(k6.advisory)}")
        for f in k6.gating:
            print("  G " + ascii(f[:300]))
        for f in k6.advisory:
            print("  A " + ascii(f[:300]))


if __name__ == "__main__":
    main()
