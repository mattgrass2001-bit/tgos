"""H-1 (THEORETICAL on systemd's side): 50-tgos-dashboard.rules says YES to org.freedesktop.systemd1.manage-units for
`start`/`restart` of tgos-status.service and tgos-attest.service. systemd hands polkit only the details `unit` and
`verb` (job type); the JOB MODE the caller chooses (`systemctl start --job-mode=...`) is not among them, so no rule can
restrict it. The YES therefore also covers

  * `--job-mode=flush`: "all queued jobs are canceled when the new job is enqueued" - every queued job of the system,
    other users' and root's included (a reboot or poweroff in progress, units still queued during the start of the PC);
  * `--job-mode=replace-irreversibly`: the start job (and tgos-attest's network-online.target) becomes irreversible, so
    while it is queued or running every transaction that would stop the unit - every reboot and poweroff, also root's
    `systemctl reboot -i` - fails as "destructive"; tgos-attest can run for minutes (network wait, 180 s limit) and may
    be started 5 times in 300 s;
  * `--job-mode=ignore-dependencies`: the unit starts without its ordering (After=) and requirements.

INV-18 says the active local user may *only* start or restart these two parameterless units. Seen here: the rule's
answer, evaluated by node with a fake `polkit` object (polkit_harness.js), does not depend on anything but unit and verb.
Seen in the container's systemd 255 (libsystemd-core-255.so strings): the manage-units details are "unit" and "verb";
the only job-mode refusals are for isolate (AllowIsolate=), triggering (stop only) and restart-dependencies (start only);
"Transaction ... is destructive" exists. Not seen: systemd 262 (TGOS's), and a real polkitd + PID 1 (needs a lab VM:
as an ordinary user in the active local session, `systemctl start --job-mode=flush tgos-status.service` while root has
a queued job, e.g. `systemctl start --no-block` of a unit ordered after a slow one; `systemctl list-jobs` before/after).

The test fails on the current code because the rule grants manage-units at all; it passes once the trigger no longer goes
through a manage-units YES (for example a pkexec helper with allow_active=yes and a fixed grammar that runs
`systemctl start --job-mode=replace` itself).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import tgos

REPO = Path(tgos.__file__).resolve().parents[2]
RULES = REPO / "packaging" / "dashboard" / "50-tgos-dashboard.rules"
HARNESS = Path(__file__).with_name("polkit_harness.js")
MANAGE = "org.freedesktop.systemd1.manage-units"


def _evaluate(cases: list[dict]) -> list:
    node = shutil.which("node")
    if node is None:            # no node: read the rule's text instead (it must not return YES for manage-units)
        text = RULES.read_text()
        grants = MANAGE in text and "polkit.Result.YES" in text
        return ["yes" if grants else None for _ in cases]
    out = subprocess.run([node, str(HARNESS), str(RULES), json.dumps(cases)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_the_rule_cannot_see_the_job_mode_so_it_must_not_grant_manage_units():
    active_local = {"local": True, "active": True, "user": "player"}
    cases = [{"action": MANAGE, "details": {"unit": unit, "verb": verb}, "subject": active_local}
             for unit in ("tgos-status.service", "tgos-attest.service") for verb in ("start", "restart")]
    answers = _evaluate(cases)
    # What systemd passes for `systemctl start --job-mode=flush tgos-status.service` is exactly the first case: the
    # job mode is not a detail, so the same YES applies to flush, replace-irreversibly and ignore-dependencies.
    granted = [f"{c['details']['verb']} {c['details']['unit']}" for c, a in zip(cases, answers) if a == "yes"]
    assert not granted, (f"{RULES.name} answers YES to {MANAGE} for: {granted}; systemd gives polkit no job mode, so "
                         "this also lets the user flush every queued job or make reboots fail (replace-irreversibly)")


def test_the_dashboard_itself_never_needs_a_job_mode():
    """Control (passes): the dashboard's own command has no --job-mode, so a fix that runs the job with a fixed mode
    loses nothing the dashboard uses."""
    from tgos.dashboard import actions
    cmd = actions.refresh_command("/usr/bin/tgos", True, interactive=False) + actions.attest_command("/usr/bin/tgos", True, None)
    assert not any(re.match(r"--job-mode|--irreversible|-i$", w) for w in cmd)
