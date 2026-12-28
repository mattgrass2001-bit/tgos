"""ROOT-side helper for the security dashboard. Never run from the GUI process.

  python3 -m tgos.dashboard.helper status [--output /run/tgos/status.json]
      Runs the policy engine exactly as `tgos status --json` does (same code path: tgos.cli.main), adds a `meta`
      block (time, boot id, boot time, TPM reset counter, kernel, virtualization) and writes the snapshot atomically,
      world-readable, so the unprivileged dashboard can display it. Started by tgos-status.service (at boot and on
      demand; see packaging/dashboard). During the start of the PC it first waits, some seconds at most, for the end
      of processes from before the capability drop (the boot splash), which PM-2 counts.

  python3 -m tgos.dashboard.helper attest [--config /etc/tgos/attestation.conf]
      Runs remote attestation (tgos.agent.agent.attest) against the verifier configured by the administrator in
      attestation.conf (the GUI cannot choose the URL), records the outcome in /run/tgos/attest-last.json and
      refreshes the status snapshot. Started by tgos-attest.service.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import grp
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
from ..evidence import strict_json_loads
from ..status import accounts
from .model import SNAPSHOT_FORMAT
from .sources import ACCOUNTS, ATTEST_RUN, ATTESTATION_CONF, RUN_DIR, STATUS_SNAPSHOT, load_attestation_conf, measured_from_now

# The check during the start and the processes from before the capability drop (DEVELOPMENT.md E-064). PM-2 fails while one
# of them is alive, and that stays so: it can still change an IOMMU group's type. But the boot splash is such a process, and
# no unit says when it is gone: plymouth-quit-wait.service is over when plymouthd closes its connections, and on the first
# real PC the process itself ended 0.19 s later. The snapshot taken in between said not_met and stayed on the dashboard.
HARDENING_RESULT = RUN_DIR / "protected-hardening.json"     # tgos-protected-hardening writes it in every protected boot
JUST_STARTED = 180      # seconds of uptime; after that only as long as systemd is still starting the system
WAIT_LIMIT = 15.0       # seconds in all; then the snapshot is taken all the same
WAIT_STEP = 0.1         # seconds between two looks
MAX_ERROR_BODY = 64 * 1024  # bytes of a verifier's refusal that are read for its reason (the agent's limit; a test keeps them equal)
MAX_REASON = 300            # characters of it kept in the run record (the agent's limit)


def run_tgos_status() -> tuple[dict, int]:
    """Exactly what `tgos status --json` prints (tgos.status.collectors + tgos.policy.checks), captured in-process."""
    from .. import cli
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.main(["status", "--json"])
    # Read as the dashboard reads the snapshot (KI-69): output that is not strict JSON becomes an error snapshot here
    # (build_snapshot), with its reason, instead of a file that the dashboard refuses without one.
    return strict_json_loads(buf.getvalue()), rc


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


def collect_meta(rc: int | None, error: str = "") -> dict:
    from ..mode import not_recorded
    from ..status.collectors import detect_virtualization
    clock, clock_err = read_tpm_clock()
    return {
        "format": SNAPSHOT_FORMAT,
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
        "last_protected_start_not_recorded": not_recorded(),            # why this start is General mode, where the chip refused (D-460)
        "error": error,
    }


def build_snapshot(runner=run_tgos_status, meta_fn=collect_meta) -> dict:
    began = measured_from_now()
    try:
        status, rc = runner()
        if not isinstance(status, dict):
            raise ValueError("tgos status --json did not print a JSON object")
        error = ""
    except Exception as exc:  # noqa: BLE001 - any failure must reach the GUI as text, never as a fake status
        status, rc, error = {"checks": [], "verdict": None, "last_attestation": None}, None, f"{type(exc).__name__}: {exc}"
    status["meta"] = {**meta_fn(rc, error), **began}
    return status


def write_atomic(path: Path, obj: dict, mode: int = 0o644, group: str = "") -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
            f.write("\n")
        if group:
            os.chown(tmp, -1, grp.getgrnam(group).gr_gid)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def write_snapshot(path: Path) -> dict:
    """Measure and write, one after the other: tgos-status.service, tgos-attest.service and a run by hand can meet, and the check that began
    first could be written last. Only root can open the lock's file, so no other program can hold it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(path.with_name(f".{path.name}.lock"), os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        snap = build_snapshot()
        with contextlib.suppress(OSError, KeyError):      # shown only (KI-07), and for administrators alone: everybody can read the snapshot
            write_atomic(path.with_name(ACCOUNTS.name), {"without_password": accounts.without_password()}, 0o640, "wheel")
        write_atomic(path, snap)
        return snap
    finally:
        os.close(lock)


def _require_root(args) -> None:
    if os.geteuid() != 0 and not args.allow_unprivileged:
        sys.exit("tgos dashboard helper must run as root (it is started by tgos-status.service / tgos-attest.service); "
                 "unprivileged runs cannot read the TPM event log and would produce misleading results.")


def _just_started() -> bool:
    """Whether this check belongs to the start of the PC. Later nothing from before the capability drop is about to end by
    itself. systemd is asked because a start can take longer than three minutes: with a slow disk, or when the passphrase
    of an encrypted one is typed late."""
    if time.clock_gettime(time.CLOCK_BOOTTIME) < JUST_STARTED:
        return True
    p = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True, timeout=10)
    return p.stdout.strip() in ("initializing", "starting")


def recorded_holders() -> dict[tuple[int, int], str]:
    """{(pid, start time): name} of the processes that still had CAP_SYS_RAWIO when tgos-protected-hardening dropped it in
    THIS boot. Anything else gives nothing to wait for: without a good result of this boot PM-2 fails whatever ends, and
    junk is for PM-2 to judge, which reads the file with the same function."""
    from ..status import collectors
    doc = collectors._json_file(str(HARDENING_RESULT))[0] or {}
    boot_id = _read("/proc/sys/kernel/random/boot_id")
    if not boot_id or doc.get("boot_id") != boot_id or doc.get("result") != "ok":
        return {}
    listed = doc.get("rawio_holders")
    out = {}
    for h in listed if isinstance(listed, list) else []:
        # The start time (field 22 of /proc/PID/stat) tells the process from a later one with the same pid. A record without
        # it was written while the process ended. The name is the process's own choice: printable ASCII only.
        if isinstance(h, dict) and type(h.get("pid")) is int and type(h.get("starttime")) is int:
            out[h["pid"], h["starttime"]] = re.sub(r"[^ -~]", "?", str(h.get("comm")))[:16]
    return out


def still_counted(holders) -> set[tuple[int, int]]:
    """Those of `holders` that PM-2's own scan counts at this moment. That includes a process that has ended but that its
    parent has not collected yet (the status of a zombie still lists its capabilities), and leaves out one that has given
    the capability up itself. The scan is not capped: PM-2's list holds 64 at most, and a recorded process after them would
    never be waited for (status tester F3)."""
    from ..status import collectors
    counted, _total, _error = collectors.rawio_holders(uncapped=True)
    return {(h["pid"], h["starttime"]) for h in counted or []} & set(holders)


def wait_for_earlier_processes() -> str:
    """Wait until PM-2 counts none of the recorded processes anymore, WAIT_LIMIT seconds at most. Returns what the journal
    should say about it, "" if there was nothing to wait for. Decides nothing: PM-2 judges what is there afterward."""
    from ..status import collectors
    recorded = recorded_holders()
    waited_for = left = still_counted(recorded) if recorded else set()
    if not left or not _just_started():
        return ""
    began = time.monotonic()
    while left and time.monotonic() - began < WAIT_LIMIT:
        time.sleep(WAIT_STEP)
        left = still_counted(left)

    def names(holders) -> str:          # as many as PM-2's own list, at most
        shown = sorted(holders)[:collectors.MAX_RAWIO_HOLDERS]
        return (", ".join(f"{pid}:{recorded[pid, start]}" for pid, start in shown)
                + (f" and {len(holders) - len(shown)} more" if len(holders) > len(shown) else ""))
    return (f"waited {time.monotonic() - began:.2f} s for the end of processes from before the capability drop: "
            f"{names(waited_for)}" + (f"; gave up, still there: {names(left)} (PM-2 counts them)" if left else ""))


def cmd_status(args) -> int:
    _require_root(args)
    try:
        waited = wait_for_earlier_processes()
    except Exception as exc:  # noqa: BLE001 - the wait is a courtesy: whatever happens in it, the snapshot is taken
        waited = f"did not wait for processes from before the capability drop: {exc!r}"
    snap = write_snapshot(Path(args.output))
    if waited:
        print(waited)
    v = snap.get("verdict") or {}
    print(f"wrote {args.output}: EAC v2 local verdict {v.get('state', 'unavailable')}"
          + (f"; error: {snap['meta']['error']}" if snap["meta"].get("error") else ""))
    return 0 if not snap["meta"].get("error") else 1


def _http_error_text(exc) -> str:
    """The verifier's reason for refusing, for the run record. The body is another party's text: the `error` of a strict
    JSON object if it has a text one (an unpaired surrogate would make the record unreadable, KI-69), else the body's
    first 300 characters as decoded (an undecodable byte becomes U+FFFD, never a surrogate)."""
    try:
        body = exc.read(MAX_ERROR_BODY).decode(errors="replace")
    except Exception:  # noqa: BLE001
        return str(exc)
    try:
        doc = strict_json_loads(body)
    except ValueError:
        doc = None
    error = doc.get("error") if isinstance(doc, dict) else None
    return error[:MAX_REASON] if isinstance(error, str) and error else body[:MAX_REASON]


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
    record.update(finished_at=int(time.time()), finished_uptime=time.clock_gettime(time.CLOCK_BOOTTIME))
    write_atomic(Path(args.run_record), record)
    write_snapshot(Path(args.output))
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
