"""ROOT-side helper for the security dashboard. Never run from the GUI process.

  python3 -m tgos.dashboard.helper status [--output /run/tgos/status.json]
      Runs the policy engine exactly as `tgos status --json` does (same code path: tgos.cli.main), adds a `meta`
      block (time, boot id, boot time, TPM reset counter, kernel, virtualization) and writes the snapshot atomically,
      world-readable, so the unprivileged dashboard can display it. Started by tgos-status.service (at boot and on
      demand; see packaging/dashboard).

  python3 -m tgos.dashboard.helper attest [--config /etc/tgos/attestation.conf]
      Runs remote attestation (tgos.agent.agent.attest) against the verifier configured by the administrator in
      attestation.conf (the GUI cannot choose the URL), records the outcome in /run/tgos/attest-last.json and
      refreshes the status snapshot. Started by tgos-attest.service.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .. import __version__
from .model import SNAPSHOT_FORMAT
from .sources import ATTEST_RUN, ATTESTATION_CONF, STATUS_SNAPSHOT, load_attestation_conf


def run_tgos_status() -> tuple[dict, int]:
    """Exactly what `tgos status --json` prints (tgos.status.collectors + tgos.policy.checks), captured in-process."""
    from .. import cli
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.main(["status", "--json"])
    return json.loads(buf.getvalue()), rc


def read_tpm_clock(timeout: int = 10) -> tuple[dict | None, str]:
    """TPM2_ReadClock via tpm2-tools: resetCount increments on every TPM reset (every boot). The dashboard compares it
    with the resetCount inside the last attestation's signed quote to tell whether that result describes this boot."""
    env = dict(os.environ, TPM2TOOLS_TCTI=os.environ.get("TPM2TOOLS_TCTI", "device:/dev/tpmrm0"))
    try:
        p = subprocess.run(["tpm2_readclock"], capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"tpm2_readclock unavailable: {exc}"
    if p.returncode != 0:
        return None, f"tpm2_readclock failed: {p.stderr.strip()[:200]}"
    return parse_readclock(p.stdout)


def parse_readclock(text: str) -> tuple[dict | None, str]:
    out = {}
    for key in ("reset_count", "restart_count"):
        m = re.search(rf"^\s*{key}:\s*(\d+)\s*$", text, re.M)
        if m:
            out[key] = int(m.group(1))
    return (out, "") if "reset_count" in out else (None, "tpm2_readclock output has no reset_count")


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def boot_time() -> int | None:
    stat = _read("/proc/stat") or ""
    m = re.search(r"^btime\s+(\d+)", stat, re.M)
    return int(m.group(1)) if m else None


def os_name() -> str:
    osr = _read("/etc/os-release") or ""
    fields = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', osr, re.M))
    return fields.get("PRETTY_NAME") or f"{fields.get('ID', '')} {fields.get('VERSION_ID', '')}".strip()


def collect_meta(rc: int | None, error: str = "", now: float | None = None) -> dict:
    from ..status.collectors import detect_virtualization
    clock, clock_err = read_tpm_clock()
    return {
        "format": SNAPSHOT_FORMAT,
        "generated_at": int(now if now is not None else time.time()),
        "generator": {"name": "tgos.dashboard.helper", "version": __version__,
                      "source": "tgos status --json (tgos.status.collectors + tgos.policy.checks)"},
        "euid": os.geteuid(),
        "status_exit_code": rc,
        "boot_id": _read("/proc/sys/kernel/random/boot_id"),
        "boot_time": boot_time(),
        "tpm_clock": clock,
        "tpm_clock_error": clock_err,
        "kernel_release": os.uname().release,
        "os": os_name(),
        "virtualization": detect_virtualization(),
        "error": error,
    }


def build_snapshot(runner=run_tgos_status, meta_fn=collect_meta) -> dict:
    try:
        status, rc = runner()
        if not isinstance(status, dict):
            raise ValueError("tgos status --json did not print a JSON object")
        error = ""
    except Exception as exc:  # noqa: BLE001 - any failure must reach the GUI as text, never as a fake status
        status, rc, error = {"checks": [], "verdict": None, "last_attestation": None}, None, f"{type(exc).__name__}: {exc}"
    status["meta"] = meta_fn(rc, error)
    return status


def write_atomic(path: Path, obj: dict, mode: int = 0o644) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
            f.write("\n")
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _require_root(args) -> None:
    if os.geteuid() != 0 and not args.allow_unprivileged:
        sys.exit("tgos dashboard helper must run as root (it is started by tgos-status.service / tgos-attest.service); "
                 "unprivileged runs cannot read the TPM event log and would produce misleading results.")


def cmd_status(args) -> int:
    _require_root(args)
    snap = build_snapshot()
    write_atomic(Path(args.output), snap)
    v = snap.get("verdict") or {}
    print(f"wrote {args.output}: EAC v2 local verdict {v.get('state', 'unavailable')}"
          + (f"; error: {snap['meta']['error']}" if snap["meta"].get("error") else ""))
    return 0 if not snap["meta"].get("error") else 1


def _http_error_text(exc) -> str:
    try:
        body = exc.read().decode(errors="replace")
        return json.loads(body).get("error") or body[:300]
    except Exception:  # noqa: BLE001
        return str(exc)


def cmd_attest(args) -> int:
    _require_root(args)
    import urllib.error

    cfg = load_attestation_conf(Path(args.config))
    record = {"format": "tgos-attest-run/1", "started_at": int(time.time()), "verifier_url": cfg.verifier_url,
              "ok": False, "state": None, "authenticated": False, "error": ""}
    rc = 1
    if not cfg.verifier_url:
        record["error"] = "; ".join(cfg.problems) or f"no VERIFIER_URL configured in {args.config}"
        rc = 3
    else:
        from ..agent.agent import attest
        try:
            signed = attest(cfg.verifier_url, pinned_key=cfg.verifier_public_key,
                            allow_insecure_http=cfg.allow_insecure_http)
            if "result" in signed:
                record["state"] = signed["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
                record["authenticated"] = signed.get("agent_check") == "authenticated"
                if record["authenticated"]:
                    record["ok"] = True
                    rc = 0
                else:   # review verifier-4/agent-7: never treat an unpinned result as an attestation
                    record["error"] = (f"result NOT authenticated: no VERIFIER_PUBLIC_KEY pinned in {args.config}, "
                                       "so it is not used")
                    rc = 5
            else:
                record["error"] = f"verifier returned no result: {json.dumps(signed)[:300]}"
        except urllib.error.HTTPError as exc:
            record["error"] = f"verifier rejected the request (HTTP {exc.code}): {_http_error_text(exc)}"
        except urllib.error.URLError as exc:
            record["error"] = f"verifier unreachable: {exc.reason}"
        except Exception as exc:  # noqa: BLE001
            record["error"] = f"{type(exc).__name__}: {exc}"
    record["finished_at"] = int(time.time())
    write_atomic(Path(args.run_record), record)
    write_atomic(Path(args.output), build_snapshot())
    print(f"attestation {'completed: ' + str(record['state']) if record['ok'] else 'FAILED: ' + record['error']}")
    return rc


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tgos-dashboard-helper", description="TGOS dashboard root helper")
    p.add_argument("--allow-unprivileged", action="store_true", help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="write the platform status snapshot")
    s.add_argument("--output", default=str(STATUS_SNAPSHOT))
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("attest", help="attest to the configured verifier, then refresh the snapshot")
    s.add_argument("--config", default=str(ATTESTATION_CONF))
    s.add_argument("--output", default=str(STATUS_SNAPSHOT))
    s.add_argument("--run-record", default=str(ATTEST_RUN))
    s.set_defaults(fn=cmd_attest)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
