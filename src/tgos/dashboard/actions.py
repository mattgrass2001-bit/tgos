"""Privileged dashboard actions: which command to run and how to explain its outcome. GTK-free (unit-tested).

The GUI runs unprivileged. Everything that needs root goes through pkexec, and pkexec and the programs it runs are named by
absolute paths, never found through the user's PATH (KI-99):

* `pkexec /usr/libexec/tgos/tgos-dashboard-trigger status|attest` (polkit action org.tgos.dashboard.trigger) starts
  tgos-status.service or tgos-attest.service, shipped in packaging/dashboard, with the job mode `fail`. The user
  of the active local session needs no password (D-073, KI-95). The units take no parameters: the attestation verifier
  URL comes from /etc/tgos/attestation.conf, which only root can edit.
* `pkexec /usr/libexec/tgos/tgos-mode protected|general --reboot` (org.tgos.mode.switch, an administrator's password).
* `pkexec /usr/bin/tgos ...` (org.tgos.dashboard.run-tgos, an administrator's password; the dialog shows the command line)
  where the trigger, the units or the mode helper are not installed: `tgos status --json`,
  `tgos attest --verifier URL --json`, `tgos mode protected|general --reboot`.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..evidence import strict_json_loads

STATUS_UNIT = "tgos-status.service"
ATTEST_UNIT = "tgos-attest.service"
PKEXEC = "/usr/bin/pkexec"
# pkexec helper shipped by packaging/dashboard/install.sh (polkit action org.tgos.dashboard.trigger): `status` or `attest`.
TRIGGER = "/usr/libexec/tgos/tgos-dashboard-trigger"
# pkexec helper shipped with tgos.mode by the image (polkit action org.tgos.mode.switch); preferred when present.
MODE_HELPER = "/usr/libexec/tgos/tgos-mode"
UNIT_DIRS = ("/etc/systemd/system", "/run/systemd/system", "/usr/local/lib/systemd/system", "/usr/lib/systemd/system",
             "/lib/systemd/system")


@dataclass
class CommandResult:
    argv: list[str]
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    spawn_error: str = ""


@dataclass
class Outcome:
    ok: bool
    message: str
    status: dict | None = None          # parsed `tgos status --json` (pkexec path)
    reload_snapshot: bool = False       # re-read /run/tgos/status.json
    details: list[str] = field(default_factory=list)
    why: str = ""                       # of a failure that has a plain reason: "cancelled" | "not here" | "password" | "blocked" | "armed"


def unit_installed(name: str, dirs=UNIT_DIRS) -> bool:
    return any((Path(d) / name).exists() for d in dirs)


def unit_startable(name: str) -> bool:
    """The dashboard starts a unit only through the trigger (D-073): both must be installed."""
    return unit_installed(name) and Path(TRIGGER).is_file() and os.access(TRIGGER, os.X_OK)


def refresh_command(tgos: str, units_available: bool) -> list[str]:
    """units_available: unit_startable(STATUS_UNIT). The trigger never asks for a password (polkit says yes or no)."""
    if units_available:
        return [PKEXEC, TRIGGER, "status"]
    return [PKEXEC, tgos, "status", "--json"]


def attest_command(tgos: str, units_available: bool, verifier_url: str | None) -> list[str] | None:
    if units_available:
        return [PKEXEC, TRIGGER, "attest"]
    if not verifier_url:
        return None
    return [PKEXEC, tgos, "attest", "--verifier", verifier_url, "--json"]


def mode_helper() -> str | None:
    return MODE_HELPER if Path(MODE_HELPER).is_file() and os.access(MODE_HELPER, os.X_OK) else None


def mode_command(tgos: str, target: str, helper: str | None = None) -> list[str]:
    """`pkexec /usr/libexec/tgos/tgos-mode TARGET --reboot` when the image ships that helper, otherwise
    `pkexec tgos mode TARGET --reboot`. Protected = clear any one-shot selection (the default entry is protected);
    General = boot the General entry once (tgos.mode semantics)."""
    if target not in ("protected", "general"):
        raise ValueError(f"unknown mode {target!r}")
    if helper:
        return [PKEXEC, helper, target, "--reboot"]
    return [PKEXEC, tgos, "mode", target, "--reboot"]


def _tail(text: str, n: int = 4) -> str:
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:])


def _spawn_failed(res: CommandResult) -> Outcome | None:
    if not res.spawn_error:
        return None
    prog = res.argv[0] if res.argv else "?"
    if prog == PKEXEC:
        return Outcome(False, "pkexec (polkit) is not available, so the dashboard cannot obtain administrator rights. "
                              f"Run `sudo {' '.join(res.argv[1:])}` in a terminal instead. ({res.spawn_error})")
    return Outcome(False, f"Could not start {prog}: {res.spawn_error}")


def _is_trigger(res: CommandResult) -> bool:
    return res.argv[:2] == [PKEXEC, TRIGGER]


def _pkexec_denied(res: CommandResult) -> Outcome | None:
    if res.argv[:1] != [PKEXEC]:
        return None
    if res.returncode == 126:
        return Outcome(False, "Authorization was cancelled. Nothing was changed.", why="cancelled")
    if res.returncode == 127 and re.search(r"authentication agent", res.stderr or "", re.I):
        return Outcome(False, "No polkit authentication agent is available to ask for the administrator password "
                              "(desktop sessions normally run one). Nothing was changed.")
    if res.returncode == 127 and _is_trigger(res):
        return Outcome(False, "Not authorized by polkit: only the user of the active local session may re-measure or attest "
                              "from the dashboard. Nothing was changed."
                              + (f" ({_tail(res.stderr, 2)})" if res.stderr.strip() else ""), why="not here")
    if res.returncode == 127:
        return Outcome(False, "Not authorized by polkit, or the tgos command was not found. Nothing was changed."
                              + (f" ({_tail(res.stderr, 2)})" if res.stderr.strip() else ""),
                       why="password" if "Not authorized" in (res.stderr or "") else "")                # what pkexec says of a wrong password too
    return None


def _unit_failed(res: CommandResult, unit: str) -> Outcome | None:
    """The trigger ran `systemctl start` as root, and it failed (pkexec's own refusals are _pkexec_denied's)."""
    if not _is_trigger(res) or res.returncode == 0:
        return None
    err = _tail(res.stderr)
    if re.search(r"not (be )?found|not loaded|no such file", err, re.I):
        msg = f"{unit} is not installed."
    else:
        msg = f"{unit} failed (exit {res.returncode}). See `journalctl -u {unit}`."
    return Outcome(False, msg + (f" [{err}]" if err else ""))


def _strict_object(text) -> tuple[dict | None, str]:
    """(object, "") when a command printed one JSON object that evidence.strict_json_loads accepts, else (None, why)."""
    if not isinstance(text, str) or not text.strip():
        return None, ""
    try:
        data = strict_json_loads(text)
    except ValueError as exc:
        return None, f"its output is not strict JSON ({exc})"
    return (data, "") if isinstance(data, dict) else (None, "its output is not a JSON object")


def _get(d, *keys):
    """d[k1][k2]... when every level is an object, else None: a result of an unexpected shape never raises here."""
    for key in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


def interpret_refresh(res: CommandResult) -> Outcome:
    for check in (_spawn_failed(res), _pkexec_denied(res), _unit_failed(res, STATUS_UNIT)):
        if check:
            return check
    if _is_trigger(res):
        return Outcome(True, "Platform status re-measured by tgos-status.service.", reload_snapshot=True)
    # pkexec tgos status --json: exit 0 = verdict met, 1 = not met; both print the status JSON. It is read as strictly as
    # the files (KI-69): output that is not strict JSON is not shown as this machine's status.
    data, why = _strict_object(res.stdout)
    if data is not None and isinstance(data.get("checks"), list):
        return Outcome(True, "Platform status re-measured (pkexec tgos status --json).", status=data)
    return Outcome(False, f"tgos status failed (exit {res.returncode}): {_tail(res.stderr) or why or 'no JSON output'}")


def interpret_attest(res: CommandResult, run_record: dict | None = None) -> Outcome:
    for check in (_spawn_failed(res), _pkexec_denied(res)):
        if check:
            return check
    if _is_trigger(res):
        rec_err = (run_record or {}).get("error") if isinstance(run_record, dict) else ""
        if res.returncode != 0:
            failed = _unit_failed(res, ATTEST_UNIT)
            msg = failed.message if failed else f"{ATTEST_UNIT} failed."
            if rec_err:
                msg = f"Attestation failed: {rec_err}"
            return Outcome(False, msg, reload_snapshot=True)
        state = (run_record or {}).get("state") if isinstance(run_record, dict) else None
        return Outcome(True, "Attestation completed" + (f": {state}" if state else "") + ".", reload_snapshot=True)
    data, _ = _strict_object(res.stdout)
    if data is not None and isinstance(data.get("result"), dict):
        state = _get(data["result"], "verdicts", "eac_linux_v2_platform_requirements", "state")
        if data.get("agent_check") != "authenticated" or res.returncode == 5:
            return Outcome(False, "The attestation result is NOT authenticated (no VERIFIER_PUBLIC_KEY pinned in "
                                  "/etc/tgos/attestation.conf), so it is not shown as valid.", reload_snapshot=True)
        return Outcome(True, f"Attestation completed: {state}.", reload_snapshot=True)
    if data is not None and isinstance(data.get("error"), str) and data["error"]:
        return Outcome(False, f"Verifier refused the attestation: {data['error'][:300]}")
    return Outcome(False, f"Attestation failed (exit {res.returncode}): {_tail(res.stderr) or 'no result'}")


REFUSED = "the restart was refused"                            # tgos.mode: logind keeps the PC on, for example while fwupd writes firmware
STAYS = "stays selected for the next start"                    # ... and General mode could not be taken back, or was chosen before already


def interpret_mode(target: str, res: CommandResult) -> Outcome:
    label = "Protected Gaming Mode" if target == "protected" else "General (developer) mode"
    for check in (_spawn_failed(res), _pkexec_denied(res)):
        if check:
            return check
    if res.returncode == 0:
        return Outcome(True, f"Next boot: {label}. Restarting now...")
    err = res.stderr or ""
    if re.search(r"invalid choice: '?mode'?", err) or re.search(r"unrecognized arguments.*mode", err):
        return Outcome(False, "This TGOS build has no `tgos mode` command yet, so the boot mode cannot be switched "
                              f"from here. Restart and choose the '{label}' entry in the boot menu instead.")
    return Outcome(False, f"Switching to {label} failed (exit {res.returncode}): {_tail(err) or 'no error output'}. "
                          "Nothing was restarted.", why="" if REFUSED not in err else "armed" if STAYS in err else "blocked")
