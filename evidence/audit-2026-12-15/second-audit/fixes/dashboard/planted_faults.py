"""Planted faults for the dashboard fix of the second audit (E-153): each is one change to the fixed code, applied to the
checkout, tested, and taken back. A fault is caught when the tests below fail.

    python3 -I evidence/audit-2026-12-15/second-audit/fixes/dashboard/planted_faults.py REPO

Run from a clean checkout of the fix: the script restores every file it changed, also when a test run fails or stops.
"""
import os
import subprocess
import sys
from pathlib import Path

TESTS = ["tests/test_audit2_dashboard.py", "tests/test_dashboard_packaging.py", "tests/test_dashboard_helper.py",
         "tests/test_dashboard_model.py", "tests/test_honest_machines.py"]

OLD_RULE = """polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" &&
        subject.local && subject.active &&
        (action.lookup("unit") == "tgos-status.service" ||
         action.lookup("unit") == "tgos-attest.service") &&
        (action.lookup("verb") == "start" || action.lookup("verb") == "restart")) {
        return polkit.Result.YES;
    }
});
"""

TRIGGER = "packaging/dashboard/tgos-dashboard-trigger"
POLICY = "packaging/dashboard/org.tgos.dashboard.policy"
INSTALL = "packaging/dashboard/install.sh"
SOURCES = "src/tgos/dashboard/sources.py"
MODEL = "src/tgos/dashboard/model.py"
ACTIONS = "src/tgos/dashboard/actions.py"
APP = "src/tgos/dashboard/app.py"

# (name, what it does, [(file, old text, new text)]); a file that does not exist yet is created when old text is None.
FAULTS = [
    ("trigger-third-verb", "the trigger also accepts `restart`",
     [(TRIGGER, 'UNITS = {"status": "tgos-status.service", "attest": "tgos-attest.service"}',
       'UNITS = {"status": "tgos-status.service", "attest": "tgos-attest.service", "restart": "tgos-status.service"}')]),
    ("trigger-passes-arguments", "the trigger passes further arguments (a job mode) on to systemctl",
     [(TRIGGER, "if len(argv) != 1 or argv[0] not in UNITS:", "if not argv or argv[0] not in UNITS:"),
      (TRIGGER, 'return [SYSTEMCTL, "start", "--job-mode=fail", UNITS[argv[0]]]',
       'return [SYSTEMCTL, "start", "--job-mode=fail", UNITS[argv[0]], *argv[1:]]')]),
    ("trigger-job-mode-flush", "the trigger starts the unit with --job-mode=flush",
     [(TRIGGER, '"--job-mode=fail"', '"--job-mode=flush"')]),
    ("trigger-job-mode-replace", "the trigger starts the unit with systemctl's default --job-mode=replace",
     [(TRIGGER, '"--job-mode=fail"', '"--job-mode=replace"')]),
    ("trigger-systemctl-by-name", "the trigger runs systemctl through PATH",
     [(TRIGGER, 'SYSTEMCTL = "/usr/bin/systemctl"', 'SYSTEMCTL = "systemctl"')]),
    ("policy-allows-inactive", "the trigger's action says yes to an inactive session",
     [(POLICY, "<allow_inactive>no</allow_inactive>", "<allow_inactive>yes</allow_inactive>")]),
    ("policy-allows-any", "the trigger's action says yes to any session (remote too)",
     [(POLICY, "<allow_any>no</allow_any>", "<allow_any>yes</allow_any>")]),
    ("policy-exec-path-not-pinned", "the trigger's action has no exec.path annotation",
     [(POLICY, '    <annotate key="org.freedesktop.policykit.exec.path">@LIBEXECDIR@/tgos/tgos-dashboard-trigger</annotate>\n',
       "")]),
    ("policy-exec-path-root-helper", "the trigger's action is pinned to the root helper, which takes arguments",
     [(POLICY, "@LIBEXECDIR@/tgos/tgos-dashboard-trigger</annotate>", "@LIBEXECDIR@/tgos/tgos-dashboard-helper</annotate>")]),
    ("policy-hides-command-line", "the message for pkexec of tgos no longer shows the command line",
     [(POLICY, "run this TGOS command as administrator: $(command_line)", "run TGOS platform tools as administrator")]),
    ("manage-units-rule-restored", "install.sh ships the old manage-units rule again",
     [("packaging/dashboard/50-tgos-dashboard.rules", None, OLD_RULE),
      (INSTALL, 'subst "$HERE/org.tgos.dashboard.policy"',
       'install -D -m 0644 "$HERE/50-tgos-dashboard.rules" "$DESTDIR$PREFIX/share/polkit-1/rules.d/50-tgos-dashboard.rules"\n'
       'subst "$HERE/org.tgos.dashboard.policy"')]),
    ("refresh-through-systemctl", "the dashboard starts tgos-status.service with systemctl (absolute path) again",
     [(ACTIONS, 'return [PKEXEC, TRIGGER, "status"]', 'return ["/usr/bin/systemctl", "start", STATUS_UNIT]')]),
    ("untrusted-flag-not-set-for-conf", "--attestation-conf does not mark the attestation untrusted",
     [(SOURCES, '("--attestation-conf", attestation_conf)', '("--attestation-conf", None)')]),
    ("untrusted-flag-not-set-for-file", "--attestation-file does not mark the attestation untrusted",
     [(SOURCES, '("--attestation-file", attestation_file)', '("--attestation-file", None)')]),
    ("model-uses-untrusted-result", "the model checks and uses an untrusted result",
     [(MODEL, "    if inp.attestation_untrusted:     # KI-98: a result", "    if False:     # KI-98: a result")]),
    ("actions-stay-on", "Run attestation and the mode switches stay on next to untrusted attestation data",
     [(MODEL, "    if inp.attestation_untrusted:     # KI-98: like", "    if False:     # KI-98: like")]),
    ("path-lookup-tgos", "tgos is looked up in PATH again",
     [(SOURCES, "    return next((p for p in TGOS_BINARIES if os.path.isfile(p) and os.access(p, os.X_OK)), TGOS_BINARIES[0])",
       '    import shutil\n    return shutil.which("tgos") or TGOS_BINARIES[0]')]),
    ("path-lookup-pkexec", "pkexec is run by its bare name (PATH)",
     [(ACTIONS, 'PKEXEC = "/usr/bin/pkexec"', 'PKEXEC = "pkexec"')]),
    ("app-sets-shell-for-bare-pkexec", "the window sets SHELL only for a bare `pkexec`",
     [(APP, "if argv[:1] == [act.PKEXEC]:", 'if argv[:1] == ["pkexec"]:')]),
]


def run_tests(repo: Path) -> tuple[int, str]:
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=repo,
                         capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(repo / "src")), timeout=900)
    last = (out.stdout.strip().splitlines() or ["?"])[-1]
    return out.returncode, last


def main(repo: Path) -> int:
    rc, last = run_tests(repo)
    print(f"baseline (no fault): exit {rc}: {last}")
    if rc != 0:
        return 1
    caught = 0
    for name, what, changes in FAULTS:
        saved: dict[Path, str | None] = {}
        try:
            for rel, old, new in changes:
                p = repo / rel
                if p not in saved:
                    saved[p] = p.read_text() if p.exists() else None
                if old is None:
                    p.write_text(new)
                    continue
                text = p.read_text()
                assert text.count(old) == 1, (name, rel, old)
                p.write_text(text.replace(old, new))
            rc, last = run_tests(repo)
        finally:
            for p, text in saved.items():
                if text is None:
                    p.unlink(missing_ok=True)
                else:
                    p.write_text(text)
        caught += rc != 0
        print(f"{'CAUGHT ' if rc != 0 else 'MISSED '} {name}: {what} -> {last}")
    print(f"{caught} of {len(FAULTS)} planted faults caught")
    rc, last = run_tests(repo)
    print(f"after restoring: exit {rc}: {last}")
    return 0 if caught == len(FAULTS) and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
