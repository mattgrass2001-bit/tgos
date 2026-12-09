"""Helpers shared by the guest-side bench scripts (stdlib only: they run on lab VMs and physical TGOS machines).

Every guest script prints exactly one JSON document on stdout (its result) and logs to stderr.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


def log(msg: str) -> None:
    print(f"[guest {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def sh(cmd, timeout: float = 600, env: dict | None = None, input: str | None = None, cwd: str | None = None) -> dict:
    """Run a command (list or shell string). Never raises; returns rc/out/err/seconds."""
    t0 = time.monotonic()
    e = dict(os.environ)
    if env:
        e.update(env)
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout,
                           env=e, input=input, cwd=cwd, errors="replace")
        return {"rc": p.returncode, "out": p.stdout, "err": p.stderr, "seconds": round(time.monotonic() - t0, 3)}
    except subprocess.TimeoutExpired as ex:
        out = ex.stdout.decode(errors="replace") if isinstance(ex.stdout, bytes) else (ex.stdout or "")
        err = ex.stderr.decode(errors="replace") if isinstance(ex.stderr, bytes) else (ex.stderr or "")
        return {"rc": 124, "out": out, "err": err + f"\n[timeout after {timeout}s]",
                "seconds": round(time.monotonic() - t0, 3)}
    except FileNotFoundError as ex:
        return {"rc": 127, "out": "", "err": str(ex), "seconds": 0.0}


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def read(path: str, default: str | None = None) -> str | None:
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return default


def boot_mode() -> dict:
    """Boot mode from the measured kernel command line marker (tgos.mode=...)."""
    cmdline = read("/proc/cmdline", "") or ""
    found = re.findall(r"(?:^|\s)tgos\.mode=(\S+)", cmdline)
    marker = found[-1] if found else None   # the last one wins, as in `tgos mode status` (src/tgos/mode.py)
    # protected / general are the TGOS modes; any other marker is a lab diagnostic variant (e.g. diag-protected-lazy)
    # and is reported under its own name so it can never be mixed into protected or general results.
    mode = marker if marker and marker not in ("general",) else "general"
    return {"mode": mode, "mode_marker": marker, "cmdline": cmdline}


def virtualization() -> str:
    r = sh(["systemd-detect-virt"], timeout=10)
    v = (r["out"] or "").strip() or "unknown"
    return v


def hardware_class() -> str:
    v = virtualization()
    return "PHYSICAL" if v == "none" else ("VIRTUAL" if v not in ("unknown", "") else "UNKNOWN")


def meminfo() -> dict:
    out = {}
    for line in (read("/proc/meminfo", "") or "").splitlines():
        k, _, rest = line.partition(":")
        parts = rest.split()
        if parts:
            try:
                out[k.strip()] = int(parts[0])
            except ValueError:
                pass
    return out


def emit(doc: dict) -> None:
    print(json.dumps(doc, indent=1, sort_keys=False))


def tail(text: str, n: int = 40) -> str:
    lines = (text or "").splitlines()
    return "\n".join(lines[-n:])
